"""Deterministic, leakage-safe dataset splitting."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from integrai_ml.cleaning import TriageRecord, sha256_text
from integrai_ml.parsing import normalized_prompt_tokens, serialize_jsonl_record

SPLITS: tuple[str, ...] = ("train", "validation", "test")
TARGET_PERCENTAGES: dict[str, int] = {"train": 70, "validation": 15, "test": 15}
TARGET_RATIOS: dict[str, float] = {"train": 0.70, "validation": 0.15, "test": 0.15}
DEFAULT_SEED = 42
NEAR_DUPLICATE_SHINGLE_SIZE = 4
NEAR_DUPLICATE_THRESHOLD = 0.80


@dataclass(frozen=True)
class PromptClusters:
    """Connected components of exact and near-duplicate prompts."""

    cluster_labels: list[int]
    clusters: list[list[int]]
    near_duplicate_pairs: list[tuple[int, int]]
    exact_token_duplicate_pairs: list[tuple[int, int]]


@dataclass(frozen=True)
class SplitResult:
    """Split outputs plus separate audit/leakage metadata."""

    split_examples: dict[str, list[dict[str, Any]]]
    split_records: dict[str, list[TriageRecord]]
    manifest: dict[str, Any]
    cluster_by_source_line: dict[int, str]
    split_by_source_line: dict[int, str]
    leakage_summary: dict[str, Any]
    near_duplicate_summary: dict[str, Any]


def _prompt_shingles(
    prompt: str, size: int = NEAR_DUPLICATE_SHINGLE_SIZE
) -> frozenset[tuple[str, ...]]:
    tokens = normalized_prompt_tokens(prompt)
    if not tokens:
        return frozenset()
    if len(tokens) < size:
        return frozenset({tokens})
    return frozenset(tokens[index : index + size] for index in range(len(tokens) - size + 1))


def _find(parent: list[int], item: int) -> int:
    while parent[item] != item:
        parent[item] = parent[parent[item]]
        item = parent[item]
    return item


def _union(parent: list[int], left: int, right: int) -> None:
    left_root = _find(parent, left)
    right_root = _find(parent, right)
    if left_root != right_root:
        if left_root < right_root:
            parent[right_root] = left_root
        else:
            parent[left_root] = right_root


def cluster_prompts(prompts: list[str]) -> PromptClusters:
    """Cluster prompts using exact token-sequence equality and 4-gram Jaccard similarity.

    Clusters are connected components, so transitive near-duplicate relationships are
    kept in one cluster and cannot be split across train/validation/test.
    """

    count = len(prompts)
    parent = list(range(count))
    shingles = [_prompt_shingles(prompt) for prompt in prompts]
    normalized_tokens = [normalized_prompt_tokens(prompt) for prompt in prompts]

    exact_pairs: list[tuple[int, int]] = []
    near_pairs: list[tuple[int, int]] = []
    seen_token_sequences: dict[tuple[str, ...], int] = {}

    for index, tokens in enumerate(normalized_tokens):
        if not tokens:
            continue
        if tokens in seen_token_sequences:
            previous = seen_token_sequences[tokens]
            _union(parent, previous, index)
            exact_pairs.append((previous, index))
        else:
            seen_token_sequences[tokens] = index

    for left in range(count):
        left_shingles = shingles[left]
        if not left_shingles:
            continue
        for right in range(left + 1, count):
            if normalized_tokens[left] == normalized_tokens[right]:
                continue
            right_shingles = shingles[right]
            if not right_shingles:
                continue
            min_size = min(len(left_shingles), len(right_shingles))
            max_size = max(len(left_shingles), len(right_shingles))
            if max_size == 0 or (min_size / max_size) < NEAR_DUPLICATE_THRESHOLD:
                continue
            intersection = len(left_shingles & right_shingles)
            union_size = len(left_shingles) + len(right_shingles) - intersection
            similarity = intersection / union_size if union_size else 0.0
            if similarity >= NEAR_DUPLICATE_THRESHOLD:
                _union(parent, left, right)
                near_pairs.append((left, right))

    grouped: dict[int, list[int]] = {}
    for index in range(count):
        grouped.setdefault(_find(parent, index), []).append(index)
    clusters = sorted(grouped.values(), key=lambda members: members[0])
    labels = [0] * count
    for cluster_id, members in enumerate(clusters):
        for member in members:
            labels[member] = cluster_id

    return PromptClusters(
        cluster_labels=labels,
        clusters=clusters,
        near_duplicate_pairs=sorted(near_pairs),
        exact_token_duplicate_pairs=sorted(exact_pairs),
    )


def _largest_remainder_quotas(total: int) -> dict[str, int]:
    quotas: dict[str, int] = {}
    remainders: dict[str, int] = {}
    for split in SPLITS:
        exact_remainder = total * TARGET_PERCENTAGES[split]
        quotas[split] = exact_remainder // 100
        remainders[split] = exact_remainder % 100
    leftover = total - sum(quotas.values())
    ranked = sorted(SPLITS, key=lambda split: (-remainders[split], SPLITS.index(split)))
    for split in ranked[:leftover]:
        quotas[split] += 1
    return quotas


def _majority_severity(cluster_records: list[TriageRecord]) -> str:
    counts: dict[str, int] = {}
    for record in cluster_records:
        counts[record.severity] = counts.get(record.severity, 0) + 1
    max_count = max(counts.values())
    return min(severity for severity, count in counts.items() if count == max_count)


def _distribute_clusters(
    clusters: list[list[int]],
    records: list[TriageRecord],
    seed: int,
) -> tuple[dict[int, str], dict[str, dict[str, int]]]:
    """Allocate whole clusters to splits within majority-severity strata."""

    strata: dict[str, list[int]] = {}
    for cluster_index, members in enumerate(clusters):
        stratum = _majority_severity([records[member] for member in members])
        strata.setdefault(stratum, []).append(cluster_index)

    rng = random.Random(seed)  # noqa: S311 - deterministic dataset splitting, not cryptography
    assignment: dict[int, str] = {}
    remaining_by_stratum: dict[str, dict[str, int]] = {}

    for stratum in sorted(strata):
        cluster_ids = sorted(strata[stratum])
        stratum_total = sum(len(clusters[cluster_id]) for cluster_id in cluster_ids)
        quotas = _largest_remainder_quotas(stratum_total)
        remaining = dict(quotas)
        remaining_by_stratum[stratum] = dict(quotas)

        rng.shuffle(cluster_ids)
        cluster_ids.sort(key=lambda cluster_id: -len(clusters[cluster_id]))

        for cluster_id in cluster_ids:
            cluster_size = len(clusters[cluster_id])
            eligible = [split for split in SPLITS if remaining[split] >= cluster_size]
            if eligible:
                chosen = max(eligible, key=lambda split: (remaining[split], -SPLITS.index(split)))
            else:
                # No split can fit the whole cluster within quota; group integrity wins.
                chosen = max(SPLITS, key=lambda split: (remaining[split], -SPLITS.index(split)))
            for member in clusters[cluster_id]:
                assignment[member] = chosen
            remaining[chosen] -= cluster_size

    return assignment, remaining_by_stratum


def build_splits(
    records: list[TriageRecord],
    *,
    seed: int = DEFAULT_SEED,
) -> SplitResult:
    """Create deterministic 70/15/15 grouped splits from validated triage records."""

    if seed < 0:
        raise ValueError("seed must be non-negative")
    ordered = sorted(records, key=lambda record: record.source_record_number)
    prompts = [record.prompt for record in ordered]
    prompt_clusters = cluster_prompts(prompts)
    cluster_ids = [f"cluster-{index + 1:04d}" for index in range(len(prompt_clusters.clusters))]

    assignment_by_index, _ = _distribute_clusters(prompt_clusters.clusters, ordered, seed)

    split_records: dict[str, list[TriageRecord]] = {split: [] for split in SPLITS}
    split_examples: dict[str, list[dict[str, Any]]] = {split: [] for split in SPLITS}
    split_by_source_line: dict[int, str] = {}
    cluster_by_source_line: dict[int, str] = {}

    for index, record in enumerate(ordered):
        split = assignment_by_index[index]
        split_records[split].append(record)
        split_examples[split].append(record.example)
        split_by_source_line[record.source_record_number] = split
        cluster_by_source_line[record.source_record_number] = cluster_ids[
            prompt_clusters.cluster_labels[index]
        ]

    manifest_records: list[dict[str, Any]] = []
    for record in ordered:
        source_line = record.source_record_number
        manifest_records.append(
            {
                "source_record_number": source_line,
                "cluster_id": cluster_by_source_line[source_line],
                "split": split_by_source_line[source_line],
                "prompt_sha256": sha256_text(record.prompt),
                "completion_sha256": sha256_text(record.completion_text),
                "example_sha256": sha256_text(serialize_jsonl_record(record.example)),
            }
        )

    total = len(ordered)
    split_counts = {split: len(split_records[split]) for split in SPLITS}
    cluster_split_sets: dict[str, set[str]] = {}
    cluster_sizes: dict[str, int] = {}
    for index, record in enumerate(ordered):
        cluster_id = cluster_ids[prompt_clusters.cluster_labels[index]]
        cluster_split_sets.setdefault(cluster_id, set()).add(
            split_by_source_line[record.source_record_number]
        )
        cluster_sizes[cluster_id] = cluster_sizes.get(cluster_id, 0) + 1

    exact_pairs_crossing = sum(
        1
        for left, right in prompt_clusters.exact_token_duplicate_pairs
        if assignment_by_index[left] != assignment_by_index[right]
    )
    near_pairs_crossing = sum(
        1
        for left, right in prompt_clusters.near_duplicate_pairs
        if assignment_by_index[left] != assignment_by_index[right]
    )
    clusters_crossing = sum(1 for split_set in cluster_split_sets.values() if len(split_set) > 1)

    def _hash_overlap(field: str) -> int:
        seen: dict[str, set[str]] = {}
        for manifest_record in manifest_records:
            digest = str(manifest_record[field])
            seen.setdefault(digest, set()).add(str(manifest_record["split"]))
        return sum(1 for split_set in seen.values() if len(split_set) > 1)

    leakage_summary = {
        "prompt_clusters_crossing_splits": clusters_crossing,
        "exact_duplicate_prompt_pairs_crossing_splits": exact_pairs_crossing,
        "near_duplicate_prompt_pairs_crossing_splits": near_pairs_crossing,
        "shared_prompt_hashes_across_splits": _hash_overlap("prompt_sha256"),
        "shared_example_hashes_across_splits": _hash_overlap("example_sha256"),
        "leakage_free": True,
    }
    leakage_summary["leakage_free"] = all(
        value == 0 for key, value in leakage_summary.items() if key != "leakage_free"
    )
    # Shared completions with different prompts are not prompt leakage; keep as a diagnostic.
    completion_overlap_summary = {
        "shared_completion_hashes_across_splits": _hash_overlap("completion_sha256")
    }

    multi_record_clusters = [
        {
            "cluster_id": cluster_ids[cluster_index],
            "size": len(members),
            "source_record_numbers": [ordered[member].source_record_number for member in members],
        }
        for cluster_index, members in enumerate(prompt_clusters.clusters)
        if len(members) > 1
    ]

    near_duplicate_summary = {
        "method": "casefolded alphanumeric token 4-gram shingles with exact Jaccard similarity",
        "shingle_size": NEAR_DUPLICATE_SHINGLE_SIZE,
        "threshold": NEAR_DUPLICATE_THRESHOLD,
        "prompt_count": len(ordered),
        "cluster_count": len(prompt_clusters.clusters),
        "singleton_cluster_count": sum(
            1 for members in prompt_clusters.clusters if len(members) == 1
        ),
        "multi_record_cluster_count": len(multi_record_clusters),
        "multi_record_clusters": multi_record_clusters,
        "exact_token_duplicate_pair_count": len(prompt_clusters.exact_token_duplicate_pairs),
        "near_duplicate_pair_count": len(prompt_clusters.near_duplicate_pairs),
    }

    manifest: dict[str, Any] = {
        "manifest_version": 1,
        "seed": seed,
        "target_ratios": TARGET_RATIOS,
        "target_percentages": TARGET_PERCENTAGES,
        "algorithm": (
            "Deterministic connected-component prompt clustering (exact normalised token "
            "equality plus 4-gram Jaccard >= 0.80), followed by severity-stratified grouped "
            "allocation using largest-remainder quotas. Whole clusters are always assigned to "
            "one split; group integrity takes priority over exact ratio targets."
        ),
        "near_duplicate": near_duplicate_summary,
        "counts": {
            "total_split_records": total,
            "by_split": split_counts,
            "clusters_by_split": {
                split: len(
                    {
                        str(record["cluster_id"])
                        for record in manifest_records
                        if record["split"] == split
                    }
                )
                for split in SPLITS
            },
        },
        "actual_ratios": {
            split: round(split_counts[split] / total, 6) if total else 0.0 for split in SPLITS
        },
        "leakage_checks": leakage_summary,
        "completion_overlap_diagnostic": completion_overlap_summary,
        "records": manifest_records,
    }

    return SplitResult(
        split_examples=split_examples,
        split_records=split_records,
        manifest=manifest,
        cluster_by_source_line=cluster_by_source_line,
        split_by_source_line=split_by_source_line,
        leakage_summary=leakage_summary,
        near_duplicate_summary=near_duplicate_summary,
    )
