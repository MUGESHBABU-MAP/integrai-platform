import json
from typing import Any

import pytest

from integrai_api.providers.strict_output import (
    ParsedTriageOutput,
    StrictOutputError,
    parse_triage_output,
    strict_json_loads,
)


def _valid_payload() -> dict[str, Any]:
    return {
        "incident_category": "Performance / Latency",
        "severity": "HIGH",
        "summary": "Checkout latency rose after deployment due to connection pool exhaustion.",
        "probable_root_causes": [
            {
                "cause": "Connection pool exhaustion",
                "evidence": "Logs show pool acquisition timeouts before the latency spike.",
                "confidence": "HIGH",
            }
        ],
        "diagnostic_steps": ["Inspect pool saturation metrics"],
        "recommended_actions": ["Verify pool limits before changing configuration"],
        "missing_information": ["Connection pool configuration"],
        "escalation_required": True,
        "uncertainty_notes": ["The exact deployment change was not supplied"],
    }


def _json_text(payload: dict[str, Any] | None = None) -> str:
    return json.dumps(payload if payload is not None else _valid_payload())


def test_parses_strict_raw_json_output() -> None:
    parsed = parse_triage_output(f"\n  {_json_text()}  \n")

    assert isinstance(parsed, ParsedTriageOutput)
    assert parsed.mode == "raw_json"
    assert parsed.result.incident_category == "Performance / Latency"
    assert parsed.result.escalation_required is True


@pytest.mark.parametrize(
    "raw_output",
    [
        f"```json\n{_json_text()}\n```",
        f"```\n{_json_text()}\n```",
        f"```JSON\n{_json_text()}\n```",
        f"  ```json\r\n{_json_text()}\r\n```  \n",
    ],
)
def test_parses_strict_single_json_fence_output(raw_output: str) -> None:
    parsed = parse_triage_output(raw_output)

    assert parsed.mode == "single_json_fence"
    assert parsed.result.severity.value == "HIGH"


@pytest.mark.parametrize(
    "raw_output",
    [
        "",
        "   ",
        "Here is the triage result:\n" + _json_text(),
        _json_text() + "\nThis is the result.",
        f"```json\n{_json_text()}\n```\ntrailing prose",
        f"prose\n```json\n{_json_text()}\n```",
        f"```json\n{_json_text()}\n```\n```json\n{_json_text()}\n```",
        f"```json\n{_json_text()}\n```more",
        f"```json\n{_json_text()}",
        f"```json {_json_text()} ```",
        f"```python\n{_json_text()}\n```",
        f"```json\n```\n{_json_text()}\n```",
        "[]",
        '"text"',
        "null",
        "{not json}",
        _json_text() + " trailing",
        _json_text()[:-1] + ",}",
    ],
)
def test_rejects_prose_ambiguous_fences_and_non_json(raw_output: str) -> None:
    with pytest.raises(StrictOutputError):
        parse_triage_output(raw_output)


def test_rejects_duplicate_keys_at_any_depth() -> None:
    duplicate_top = _json_text().replace('"summary":', '"summary": "First summary", "summary":', 1)
    payload = _valid_payload()
    payload["probable_root_causes"][0]["confidence"] = "HIGH"
    duplicate_nested = _json_text(payload).replace(
        '"confidence": "HIGH"',
        '"confidence": "HIGH", "confidence": "LOW"',
        1,
    )

    for raw_output in (duplicate_top, duplicate_nested):
        with pytest.raises(StrictOutputError, match="duplicate keys"):
            parse_triage_output(raw_output)


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_rejects_non_finite_json_constants(constant: str) -> None:
    payload = _valid_payload()
    payload["escalation_required"] = "__CONSTANT__"
    raw_output = _json_text(payload).replace('"__CONSTANT__"', constant)

    with pytest.raises(StrictOutputError, match="non-finite"):
        parse_triage_output(raw_output)


def test_strict_json_loads_exposes_structural_errors_only() -> None:
    with pytest.raises(StrictOutputError, match="not valid JSON"):
        strict_json_loads("{")
    assert strict_json_loads('{"ok": true}') == {"ok": True}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("incident_category", "   "),
        ("severity", "SEVERE"),
        ("summary", ""),
        ("probable_root_causes", []),
        ("diagnostic_steps", ["   "]),
        ("recommended_actions", []),
        ("missing_information", []),
        ("escalation_required", "true"),
        ("uncertainty_notes", []),
    ],
)
def test_rejects_schema_invalid_output(field: str, value: object) -> None:
    payload = _valid_payload()
    payload[field] = value

    with pytest.raises(StrictOutputError, match="TriageResult schema"):
        parse_triage_output(_json_text(payload))


@pytest.mark.parametrize("field", list(_valid_payload()))
def test_rejects_missing_triage_fields(field: str) -> None:
    payload = _valid_payload()
    payload.pop(field)

    with pytest.raises(StrictOutputError, match="TriageResult schema"):
        parse_triage_output(_json_text(payload))


def test_rejects_extra_fields_without_stripping_them() -> None:
    payload = _valid_payload()
    payload["raw_analysis"] = "unexpected extra field"

    with pytest.raises(StrictOutputError, match="TriageResult schema"):
        parse_triage_output(_json_text(payload))
