"""Tests for Markdown fence handling, strict JSON parsing and whitespace normalisation."""

from __future__ import annotations

import json

import pytest

from integrai_ml.parsing import (
    CompletionParseError,
    canonical_json_text,
    normalize_text_whitespace,
    parse_completion,
)
from tests.helpers import completion_text, make_triage_payload


def test_markdown_json_fence_is_removed_and_json_canonicalised() -> None:
    payload = make_triage_payload(packet_capture_filters=["eapol"])
    completion = "\n```json\n" + completion_text(payload) + "\n```\n"

    parsed = parse_completion(completion)

    assert parsed.fence_removed is True
    assert parsed.parse_mode == "fenced_json"
    assert parsed.payload == payload
    assert parsed.payload["packet_capture_filters"] == ["eapol"]
    canonical = canonical_json_text(parsed.payload)
    assert canonical == json.dumps(payload, ensure_ascii=False, indent=2)
    assert not canonical.startswith("```")


def test_raw_json_object_needs_no_fence_removal() -> None:
    payload = make_triage_payload()
    parsed = parse_completion(completion_text(payload))

    assert parsed.fence_removed is False
    assert parsed.parse_mode == "raw_json"
    assert parsed.payload == payload


def test_plain_fence_without_language_is_supported() -> None:
    parsed = parse_completion('```\n{"key": "value"}\n```')

    assert parsed.fence_removed is True
    assert parsed.payload == {"key": "value"}


@pytest.mark.parametrize(
    ("completion", "expected_code"),
    [
        ("```python\n{}\n```", "unsupported_markdown_fence"),
        ("```json\n{}\ntrailing text", "malformed_markdown_fence"),
        ("```json", "malformed_markdown_fence"),
    ],
)
def test_malformed_or_non_json_fences_are_rejected(completion: str, expected_code: str) -> None:
    with pytest.raises(CompletionParseError) as error_info:
        parse_completion(completion)

    assert error_info.value.code == expected_code
    assert error_info.value.message


def test_fenced_invalid_json_is_rejected_without_repair() -> None:
    with pytest.raises(CompletionParseError) as error_info:
        parse_completion('```json\n{"broken": }\n```')

    error = error_info.value
    assert error.code == "malformed_json_completion"
    assert "Markdown JSON fence" in error.message
    assert "not attempted" in error.message


def test_prose_before_json_object_is_not_extracted() -> None:
    completion = '# Evaluation\n\nHere is some prose.\n\n{"incident_category": "x"}'

    with pytest.raises(CompletionParseError) as error_info:
        parse_completion(completion)

    error = error_info.value
    assert error.code == "malformed_json_completion"
    assert "Non-JSON prose precedes the first '{'" in error.message
    assert "not extracted" in error.message


def test_non_object_json_is_rejected() -> None:
    with pytest.raises(CompletionParseError) as error_info:
        parse_completion('["not", "an", "object"]')

    assert error_info.value.code == "completion_not_json_object"


def test_duplicate_json_keys_are_rejected_without_silent_overwrite() -> None:
    with pytest.raises(CompletionParseError) as error_info:
        parse_completion('{"severity": "LOW", "severity": "HIGH"}')

    assert error_info.value.code == "malformed_json_completion"
    assert "duplicate JSON key" in error_info.value.message


def test_whitespace_normalisation_only_changes_outer_whitespace_and_line_endings() -> None:
    raw = "  Line one\r\nLine two with  double  spaces\rLine three  \r\n"

    assert normalize_text_whitespace(raw) == "Line one\nLine two with  double  spaces\nLine three"
