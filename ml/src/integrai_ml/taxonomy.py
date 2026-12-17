"""Category naming analysis and a deterministic, report-only taxonomy proposal."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

UNCLASSIFIED_DOMAIN = "Unclassified / Manual Review"


@dataclass(frozen=True)
class TaxonomyDomain:
    name: str
    description: str
    pattern: str


# Domains are ordered by intended priority when a raw category spans several concerns.
# The mapping is a proposal only: source incident_category values are never rewritten.
TAXONOMY_DOMAINS: tuple[TaxonomyDomain, ...] = (
    TaxonomyDomain(
        "Security & Access",
        "Authentication, authorisation, access control, credential compromise, prompt injection, "
        "privacy, and security incidents.",
        r"security|authenticat|authoriz|\bauth\b|credential|access control|unauthori[sz]ed|"
        r"brute force|prompt injection|jailbreak|exfiltration|compromise|intrusion|malware|"
        r"ransomware|phishing|identity|\bsso\b|\bmfa\b|permission|privilege|\bacl\b|encryption|"
        r"certificate|\btls\b|\bssl\b|firewall|compliance|\bwaf\b|attack|\btoken\b|"
        r"social engineering|pretexting|privacy|insecure communication",
    ),
    TaxonomyDomain(
        "Hardware & Firmware",
        "Physical devices, hardware components, firmware/driver compatibility, power, cooling, "
        "and device connectivity.",
        r"hardware|firmware|\bdriver|power management|thermal|overheat|battery|\bfan\b|sensor|"
        r"motherboard|\bpdu\b|\bups\b|chassis|\biot\b|device|bluetooth|physical|liquid cooling",
    ),
    TaxonomyDomain(
        "Network & Connectivity",
        "Network transport, DNS, routing, load balancing, service mesh, and connectivity paths.",
        r"network|connectiv|connection problems|\bdns\b|routing|\broute\b|load balanc|service mesh|"
        r"\bvpn\b|\bnat\b|\bmtu\b|handshake|\beapol\b|packet|bandwidth|\bwan\b|\blan\b|wifi|"
        r"wireless|proxy|gateway|port exhaustion|socket|\btcp\b|\budp\b|\bbgp\b",
    ),
    TaxonomyDomain(
        "Database & Data Store",
        "Databases, SQL, cache/data stores, transactions, locking, replication, and query issues.",
        r"database|\bdb\b|\bsql\b|mongodb|oracle|postgres|mysql|redis\b|cache|data_store|"
        r"data store|lock contention|deadlock|\block\b|transaction|replica|shard|tablespace|query|"
        r"\bcdb\b|\bdb_|_db\b|master data",
    ),
    TaxonomyDomain(
        "Storage & Data Integrity",
        "Storage systems, backups/restores, disk space, filesystems, retention, corruption, "
        "synchronisation and data consistency.",
        r"storage|backup|\bdisk\b|disk group|free space|space problems|\bspace\b|filesystem|"
        r"file system|file service|\bnfs\b|\bsmb\b|\bcifs\b|\bsan\b|\bnas\b|corruption|data loss|"
        r"lost write|integrity|consistency|synchroni[sz]ation|replication|restore|archive|"
        r"retention|capacity|volume|quota",
    ),
    TaxonomyDomain(
        "Integration & Messaging",
        "Integrations, APIs, message queues/brokers, streaming, ingestion, and middleware.",
        r"integration|\bapi\b|message|\bmq\b|queue|kafka|consumer|producer|webhook|\betl\b|"
        r"middleware|interface|connector|broker|stream|event bus|idoc|ingestion|distribution",
    ),
    TaxonomyDomain(
        "Application & Software",
        "Application logic, services, code/runtime failures, parsing, rendering, CI/CD, and "
        "background processing.",
        r"application|\bapp\b|microservice|\bcode\b|logic|crash|exception|runtime|service\b|"
        r"software|\bbug\b|defect|function|lambda|worker|thread|process|\bci\b|\bcd\b|build|"
        r"release|rollout|pipeline|asset|algorithm|memory leak|session|startup|dependency|"
        r"package|parsing|rendering|graphics|automation|background job|concurrency|race condition|"
        r"validation|slam|mapping|update task|sm13",
    ),
    TaxonomyDomain(
        "Platform & Infrastructure",
        "Compute/platform infrastructure, clusters, orchestration, distributed-system consensus, "
        "and operational controls.",
        r"infrastructure|cluster|kubernetes|\bk8s\b|container|\bpod\b|virtualiz|hypervisor|etcd|"
        r"consensus|distributed system|\bsystem\b|architecture|platform|scheduler|orchestrat|"
        r"\bnode\b|flood control|rate limit|throttle|operational",
    ),
    TaxonomyDomain(
        "Configuration & Change",
        "Configuration drift/mismatch, change management, deployment settings, upgrades and "
        "patches.",
        r"config|misconfig|change management|provision|setting|drift|template|upgrade|patch|"
        r"deployment|change",
    ),
    TaxonomyDomain(
        "Performance & Capacity",
        "Performance degradation, latency, contention, resource exhaustion, saturation, lag and "
        "capacity imbalance.",
        r"performance|degradation|throughput|\bslow\b|saturation|resource exhaustion|exhaustion|"
        r"contention|\blag\b|backlog|congestion|bottleneck|timeout|overload|rebalance|storm|"
        r"starvation|memory pressure|\bcpu\b|\bmemory\b|work process|partition skew|"
        r"distribution imbalance|skew|imbalance",
    ),
    TaxonomyDomain(
        "Availability & Resilience",
        "Service availability, outages, failover, recovery, stability and resilience.",
        r"availability|outage|downtime|failover|disruption|stability|unstable|instability|"
        r"\bhealth\b|crashloop|eviction|recovery|resilien|unavailable|\bdown\b|\bhealth_|"
        r"cascading",
    ),
    TaxonomyDomain(
        "Observability & Monitoring",
        "Monitoring, logging, metrics, alerting, tracing and telemetry.",
        r"monitoring|observability|logging|log management|logs?\b|metrics|alert|tracing|"
        r"telemetry|dashboard",
    ),
    TaxonomyDomain(
        "Business Process & Domain Workflow",
        "Business-domain workflow and transaction failures (for example invoice, inventory or "
        "goods-movement processes).",
        r"invoice|financial|inventory|goods movement|reconciliation|business|\border\b|sap mm|"
        r"sap fi|sap sd|sap wm|information request|strategic communication|inventory management|"
        r"price variance|tolerance exceeded|mrp|planning",
    ),
    TaxonomyDomain(
        "AI & Model Safety",
        "AI/ML system behaviour, agents and model-safety concerns.",
        r"\bai\b|multi-agent|agentic|machine learning|\bml\b",
    ),
)

_COMPILED_DOMAINS: tuple[tuple[TaxonomyDomain, re.Pattern[str]], ...] = tuple(
    (domain, re.compile(domain.pattern)) for domain in TAXONOMY_DOMAINS
)


def _counts_by_category(categories: list[str]) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for category in categories:
        counts[category] = counts.get(category, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold(), item[0]))


def propose_category_mapping(raw_category: str) -> dict[str, Any]:
    """Return a deterministic, report-only taxonomy suggestion for one raw category."""

    lowered = raw_category.casefold()
    matched = [domain.name for domain, pattern in _COMPILED_DOMAINS if pattern.search(lowered)]
    if not matched:
        return {
            "raw_category": raw_category,
            "proposed_category": UNCLASSIFIED_DOMAIN,
            "matched_domains": [],
            "mapping_confidence": "unclassified",
            "requires_manual_review": True,
        }
    if len(matched) == 1:
        return {
            "raw_category": raw_category,
            "proposed_category": matched[0],
            "matched_domains": matched,
            "mapping_confidence": "single_domain",
            "requires_manual_review": False,
        }
    return {
        "raw_category": raw_category,
        "proposed_category": matched[0],
        "matched_domains": matched,
        "mapping_confidence": "composite_ambiguous",
        "requires_manual_review": True,
    }


def _trait_summary(categories: list[str], distinct_counts: list[tuple[str, int]]) -> dict[str, Any]:
    def record_count(predicate: Any) -> int:
        return sum(1 for category in categories if predicate(category))

    def distinct_count(predicate: Any) -> int:
        return sum(1 for category, _ in distinct_counts if predicate(category))

    def examples(predicate: Any, limit: int = 12) -> list[str]:
        return sorted({category for category in categories if predicate(category)})[:limit]

    traits: dict[str, tuple[Any, Any]] = {
        "contains_slash": (lambda c: "/" in c, lambda c: "/" in c),
        "contains_spaced_slash": (
            lambda c: bool(re.search(r"\s/|/\s", c)),
            lambda c: bool(re.search(r"\s/|/\s", c)),
        ),
        "contains_spaced_hyphen": (lambda c: " - " in c, lambda c: " - " in c),
        "contains_underscore": (lambda c: "_" in c, lambda c: "_" in c),
        "contains_ampersand": (lambda c: "&" in c, lambda c: "&" in c),
        "all_lowercase": (lambda c: c == c.lower(), lambda c: c == c.lower()),
        "dotted_uppercase_code": (
            lambda c: bool(re.match(r"^[A-Z][A-Z0-9_.]+$", c)),
            lambda c: bool(re.match(r"^[A-Z][A-Z0-9_.]+$", c)),
        ),
        "contains_digit": (
            lambda c: bool(re.search(r"\d", c)),
            lambda c: bool(re.search(r"\d", c)),
        ),
    }
    summary: dict[str, Any] = {}
    for name, (record_predicate, category_predicate) in traits.items():
        summary[name] = {
            "record_count": record_count(record_predicate),
            "distinct_category_count": distinct_count(category_predicate),
            "examples": examples(category_predicate),
        }

    case_groups: dict[str, set[str]] = {}
    for category in categories:
        case_groups.setdefault(category.strip().casefold(), set()).add(category)
    case_only_variants = [
        sorted(group)
        for key, group in sorted(case_groups.items())
        if len(group) > 1 and len({item.strip() for item in group}) > 1
    ]
    summary["case_variant_groups"] = case_only_variants
    return summary


def analyze_categories(categories: list[str]) -> dict[str, Any]:
    """Analyse raw incident_category labels and build the taxonomy proposal report data."""

    distinct_counts = _counts_by_category(categories)
    frequency = dict(distinct_counts)
    record_count = len(categories)
    distinct_count = len(distinct_counts)
    singleton_categories = [category for category, count in distinct_counts if count == 1]
    repeated_categories = [(category, count) for category, count in distinct_counts if count > 1]

    mapping: list[dict[str, Any]] = []
    status_record_counts = {
        "single_domain": 0,
        "composite_ambiguous": 0,
        "unclassified": 0,
    }
    status_category_counts = {
        "single_domain": 0,
        "composite_ambiguous": 0,
        "unclassified": 0,
    }
    primary_domain_counts: dict[str, int] = {}
    primary_domain_category_counts: dict[str, int] = {}
    for raw_category, count in distinct_counts:
        proposal = propose_category_mapping(raw_category)
        proposal["record_count"] = count
        mapping.append(proposal)
        confidence = str(proposal["mapping_confidence"])
        status_record_counts[confidence] += count
        status_category_counts[confidence] += 1
        primary = str(proposal["proposed_category"])
        primary_domain_counts[primary] = primary_domain_counts.get(primary, 0) + count
        primary_domain_category_counts[primary] = primary_domain_category_counts.get(primary, 0) + 1

    domains = [
        {
            "name": domain.name,
            "description": domain.description,
            "primary_record_count": primary_domain_counts.get(domain.name, 0),
            "primary_category_count": primary_domain_category_counts.get(domain.name, 0),
        }
        for domain in TAXONOMY_DOMAINS
    ]
    domains.append(
        {
            "name": UNCLASSIFIED_DOMAIN,
            "description": "Categories with no confident keyword match; requires human assignment.",
            "primary_record_count": primary_domain_counts.get(UNCLASSIFIED_DOMAIN, 0),
            "primary_category_count": primary_domain_category_counts.get(UNCLASSIFIED_DOMAIN, 0),
        }
    )

    return {
        "record_count": record_count,
        "distinct_category_count": distinct_count,
        "singleton_category_count": len(singleton_categories),
        "singleton_record_count": len(singleton_categories),
        "repeated_category_count": len(repeated_categories),
        "repeated_record_count": sum(count for _, count in repeated_categories),
        "top_categories": [
            {
                "raw_category": category,
                "count": count,
                "percentage_of_records": round(100 * count / record_count, 2)
                if record_count
                else 0.0,
            }
            for category, count in distinct_counts[:25]
        ],
        "category_frequencies": [
            {
                "raw_category": category,
                "count": count,
                "percentage_of_records": round(100 * count / record_count, 2)
                if record_count
                else 0.0,
            }
            for category, count in distinct_counts
        ],
        "naming_traits": _trait_summary(categories, distinct_counts),
        "taxonomy_proposal": {
            "name": "IntegrAI proposed incident taxonomy v1",
            "status": "proposal_only_no_automatic_relabelling",
            "domains": domains,
            "mapping_status": {
                "record_counts": status_record_counts,
                "distinct_category_counts": status_category_counts,
            },
            "mapping": mapping,
        },
        "frequency_by_category": frequency,
    }
