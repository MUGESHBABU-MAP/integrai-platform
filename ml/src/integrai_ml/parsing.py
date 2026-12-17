"""Strict JSONL and completion parsing helpers."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

JSON_FENCE_INFO_VALUES = frozenset({"", "json"})


class CompletionParseError(ValueError):
    """Raised when a completion cannot be parsed without repairing its content."""

    def __init__(self, code: str, message: str, *, completion_form: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.completion_form = completion_form


@dataclass(frozen=True)
class ParsedCompletion:
    """A strictly parsed JSON completion."""

    payload: dict[str, Any]
    parse_mode: str
    fence_removed: bool
    completion_form: str


def normalize_text_whitespace(value: str) -> str:
    """Normalise line endings and outer whitespace without altering inner content."""

    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _reject_non_standard_constant(value: str) -> Any:
    raise ValueError(f"non-standard JSON constant: {value!r}")


def strict_json_loads(text: str) -> Any:
    """Parse JSON while rejecting duplicate keys and non-standard constants."""

    return json.loads(
        text,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_non_standard_constant,
    )


def canonical_json_text(value: Any) -> str:
    """Render JSON deterministically with structural whitespace normalised."""

    return json.dumps(value, ensure_ascii=False, indent=2)


def _completion_form(completion: str) -> str:
    stripped = completion.strip()
    if stripped.startswith("```"):
        return "fenced_markdown"
    if stripped.startswith("{"):
        return "raw_json_text"
    return "plain_text"


def _json_error_detail(error: json.JSONDecodeError) -> str:
    return f"{error.msg} (line {error.lineno}, column {error.colno}, character {error.pos})"


def parse_completion(completion: str) -> ParsedCompletion:
    """Parse a completion that must be one JSON object, optionally behind one JSON fence.

    Markdown fences are removed only when a single fence wraps the entire
    completion. No malformed JSON is repaired or extracted from surrounding prose.
    """

    completion_form = _completion_form(completion)
    normalized = completion.replace("\r\n", "\n").replace("\r", "\n").strip()

    body = normalized
    parse_mode = "raw_json"
    fence_removed = False

    if normalized.startswith("```"):
        first_newline = normalized.find("\n")
        if first_newline == -1:
            raise CompletionParseError(
                "malformed_markdown_fence",
                "Completion starts with a Markdown fence but has no complete fenced block; "
                "automatic repair was not attempted.",
                completion_form=completion_form,
            )

        fence_info = normalized[3:first_newline].strip().lower()
        if "`" in fence_info:
            raise CompletionParseError(
                "malformed_markdown_fence",
                "Completion has a malformed Markdown fence opener; "
                "automatic repair was not attempted.",
                completion_form=completion_form,
            )
        if fence_info not in JSON_FENCE_INFO_VALUES:
            raise CompletionParseError(
                "unsupported_markdown_fence",
                f"Completion uses an unsupported Markdown fence language {fence_info!r}; "
                "only a single JSON fence is removed.",
                completion_form=completion_form,
            )
        if not normalized.endswith("```"):
            raise CompletionParseError(
                "malformed_markdown_fence",
                "Completion starts with a Markdown fence but does not end with a closing fence; "
                "automatic repair was not attempted.",
                completion_form=completion_form,
            )

        body = normalized[first_newline + 1 : -3].strip()
        parse_mode = "fenced_json"
        fence_removed = True

    try:
        parsed = strict_json_loads(body)
    except json.JSONDecodeError as error:
        prefix = ""
        if not fence_removed and not normalized.startswith("{"):
            first_brace = normalized.find("{")
            if first_brace > 0:
                prefix = (
                    f"Non-JSON prose precedes the first '{{' at character {first_brace}; "
                    "the embedded object was not extracted. "
                )
        detail = f"{prefix}JSON parsing failed: {_json_error_detail(error)}."
        if fence_removed:
            detail = (
                "Completion has a Markdown JSON fence, but the enclosed content is invalid. "
                f"{detail} Automatic repair was not attempted."
            )
        else:
            detail = f"Completion is not valid JSON. {detail} Automatic repair was not attempted."
        raise CompletionParseError(
            "malformed_json_completion",
            detail,
            completion_form=completion_form,
        ) from error
    except ValueError as error:
        raise CompletionParseError(
            "malformed_json_completion",
            f"Completion is not valid strict JSON: {error}. Automatic repair was not attempted.",
            completion_form=completion_form,
        ) from error

    if not isinstance(parsed, dict):
        raise CompletionParseError(
            "completion_not_json_object",
            f"Completion JSON must be an object, found {type(parsed).__name__}.",
            completion_form=completion_form,
        )

    return ParsedCompletion(
        payload=parsed,
        parse_mode=parse_mode,
        fence_removed=fence_removed,
        completion_form=completion_form,
    )


def serialize_jsonl_record(record: dict[str, Any]) -> str:
    """Serialise one compact, deterministic JSONL row without a trailing newline."""

    return json.dumps(record, ensure_ascii=False, separators=(",", ":"))


def jsonl_bytes(records: list[dict[str, Any]]) -> bytes:
    """Serialise records as UTF-8 JSONL, ending with a newline when non-empty."""

    if not records:
        return b""
    return ("\n".join(serialize_jsonl_record(record) for record in records) + "\n").encode("utf-8")


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def normalized_prompt_tokens(prompt: str) -> tuple[str, ...]:
    """Tokenise a prompt for conservative duplicate/near-duplicate detection."""

    return tuple(_TOKEN_RE.findall(prompt.casefold()))
