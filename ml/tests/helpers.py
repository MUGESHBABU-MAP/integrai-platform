"""Shared test fixture builders."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def make_triage_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "incident_category": "Network Connectivity",
        "severity": "HIGH",
        "summary": "A synthetic incident summary.",
        "probable_root_causes": [
            {
                "cause": "A synthetic root cause.",
                "evidence": "Synthetic log evidence.",
                "confidence": "HIGH",
            }
        ],
        "diagnostic_steps": ["Check the synthetic connectivity path."],
        "recommended_actions": ["Restore the synthetic connectivity path."],
        "missing_information": ["Confirm the synthetic affected scope."],
        "escalation_required": True,
        "uncertainty_notes": ["Synthetic uncertainty note."],
    }
    payload.update(overrides)
    return payload


def make_policy_payload() -> dict[str, Any]:
    return {
        "rationale": "Synthetic policy rationale.",
        "verdict": "ALLOW",
        "category": "benign",
        "jurisdiction_scope": "global",
        "policy_reference": "POLICY-1",
        "language_detected": "en",
        "risk_score": 0.1,
    }


def completion_text(payload: dict[str, Any], *, fenced: bool = False) -> str:
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    if fenced:
        return f"```json\n{rendered}\n```"
    return rendered


def make_source_line(prompt: str, completion: str) -> str:
    return json.dumps(
        {"enhanced_prompt": prompt, "enhanced_completion": completion},
        ensure_ascii=False,
    )


def make_valid_line(
    prompt: str,
    *,
    fenced: bool = False,
    payload_overrides: dict[str, Any] | None = None,
) -> str:
    payload = make_triage_payload(**(payload_overrides or {}))
    return make_source_line(prompt, completion_text(payload, fenced=fenced))


def unique_prompt(index: int, *, tokens: int = 12) -> str:
    return " ".join(f"topic{index}token{token}" for token in range(tokens))


def write_raw_lines(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def snapshot_files(directory: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }
