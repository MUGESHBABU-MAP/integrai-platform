"""Strict parsing for raw model output before backend schema validation (ADR-0011)."""

import json
import re
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import ValidationError

from integrai_api.schemas.incident import TriageResult

OutputParseMode = Literal["raw_json", "single_json_fence"]

_SINGLE_FENCE_PATTERN = re.compile(
    r"\A```(?:json)?[ \t]*\r?\n(?P<body>.*?)\r?\n```\Z",
    re.DOTALL | re.IGNORECASE,
)


class StrictOutputError(ValueError):
    """Raised when raw model output does not satisfy the strict contract."""


@dataclass(frozen=True)
class ParsedTriageOutput:
    """Validated triage result together with the explicit parse mode used."""

    result: TriageResult
    mode: OutputParseMode


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise StrictOutputError("JSON object contains duplicate keys.")
        result[key] = value
    return result


def _reject_non_finite_constant(value: str) -> Any:
    raise StrictOutputError(f"JSON contains unsupported non-finite number: {value}.")


def strict_json_loads(text: str) -> Any:
    """Decode strict JSON, rejecting duplicate keys and non-finite constants."""

    try:
        return json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_finite_constant,
        )
    except StrictOutputError:
        raise
    except json.JSONDecodeError as exc:
        raise StrictOutputError("Value is not valid JSON.") from exc


def _extract_json_object_text(raw_output: str) -> tuple[str, OutputParseMode]:
    stripped = raw_output.strip()
    if not stripped:
        raise StrictOutputError("Model output is empty.")

    if stripped.startswith("```"):
        match = _SINGLE_FENCE_PATTERN.fullmatch(stripped)
        if match is None:
            raise StrictOutputError(
                "Model output must be raw JSON or exactly one surrounding JSON code fence."
            )
        body = match.group("body")
        if "```" in body:
            raise StrictOutputError("Model output must not contain multiple code fences.")
        return body.strip(), "single_json_fence"

    return stripped, "raw_json"


def parse_triage_output(raw_output: str) -> ParsedTriageOutput:
    """Parse raw model output and validate it against the nine-field backend contract.

    Only stripped raw JSON or one surrounding Markdown JSON fence is accepted. No prose
    extraction, field synthesis, repair, truncation recovery or schema coercion is performed.
    """

    if not isinstance(raw_output, str):
        raise StrictOutputError("Model output must be a string.")

    json_text, mode = _extract_json_object_text(raw_output)
    parsed = strict_json_loads(json_text)
    if not isinstance(parsed, dict):
        raise StrictOutputError("Model output must contain a JSON object.")

    try:
        result = TriageResult.model_validate(parsed)
    except ValidationError as exc:
        raise StrictOutputError("Model output does not satisfy the TriageResult schema.") from exc

    return ParsedTriageOutput(result=result, mode=mode)
