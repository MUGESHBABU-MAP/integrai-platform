"""Tests for exact and near-duplicate prompt clustering."""

from __future__ import annotations

from integrai_ml.splitting import cluster_prompts
from tests.helpers import unique_prompt


def test_exact_prompts_cluster_together_after_token_normalisation() -> None:
    prompts = ["same prompt", "different", "Same prompt."]

    clusters = cluster_prompts(prompts)

    assert clusters.cluster_labels == [0, 1, 0]
    assert clusters.clusters == [[0, 2], [1]]
    assert clusters.exact_token_duplicate_pairs == [(0, 2)]
    assert clusters.near_duplicate_pairs == []


def test_near_duplicates_form_transitive_clusters() -> None:
    tokens = [f"token{index}" for index in range(60)]
    base = " ".join(tokens)
    variant_one = " ".join(
        "changedten" if index == 10 else token for index, token in enumerate(tokens)
    )
    variant_two = " ".join(
        "changedten" if index == 10 else "changedthirty" if index == 30 else token
        for index, token in enumerate(tokens)
    )

    clusters = cluster_prompts([base, variant_one, variant_two])

    # base-variant_one and variant_one-variant_two are >= 0.80, but base-variant_two is not.
    assert clusters.clusters == [[0, 1, 2]]
    assert (0, 1) in clusters.near_duplicate_pairs
    assert (1, 2) in clusters.near_duplicate_pairs
    assert (0, 2) not in clusters.near_duplicate_pairs


def test_unrelated_prompts_remain_separate_clusters() -> None:
    prompts = [unique_prompt(index, tokens=16) for index in range(8)]

    clusters = cluster_prompts(prompts)

    assert clusters.clusters == [[index] for index in range(8)]
    assert clusters.near_duplicate_pairs == []
    assert clusters.exact_token_duplicate_pairs == []
