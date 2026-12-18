"""Deterministic synthetic mock provider for explicit local development use only."""

from integrai_api.providers.model import ModelProviderInfo, TriageRequest
from integrai_api.schemas.incident import (
    Confidence,
    ProbableRootCause,
    Severity,
    TriageResult,
)

_PROVIDER_NAME = "mock"
_MODEL_NAME = "mock-incident-triage-v1"
_SYNTHETIC_LABEL = f"Illustrative synthetic output from MockModelProvider ({_MODEL_NAME})"


def _clip(value: str | None, max_length: int) -> str:
    return (value or "").strip()[:max_length]


def _parse_severity(value: str) -> Severity:
    try:
        return Severity(value.strip().upper())
    except ValueError:
        return Severity.UNKNOWN


class MockModelProvider:
    """Deterministic synthetic provider for local demos and tests only.

    It performs no inference, uses no randomness, clocks, network calls or external
    services, and deliberately ignores ``raw_logs``. It must be explicitly opted into,
    is rejected in production, is never a fallback for another provider and its output
    is never evaluation evidence (ADR-0010).
    """

    _INFO = ModelProviderInfo(
        provider=_PROVIDER_NAME,
        model=_MODEL_NAME,
        available=True,
        reason=(
            "Deterministic synthetic mock provider enabled explicitly for local development; "
            "not real AI inference."
        ),
        synthetic=True,
    )

    @property
    def info(self) -> ModelProviderInfo:
        return self._INFO

    async def status(self) -> ModelProviderInfo:
        return self._INFO

    async def triage(self, request: TriageRequest) -> TriageResult:
        title = _clip(request.title, 160) or "Untitled incident"
        category = _clip(request.category, 100) or "Unclassified"
        service = _clip(request.service, 120)
        environment = _clip(request.environment, 120)
        logs_supplied = bool((request.raw_logs or "").strip())
        severity = _parse_severity(request.severity)

        context_parts: list[str] = []
        if service:
            context_parts.append(f"service {service}")
        if environment:
            context_parts.append(f"environment {environment}")
        context = f" ({', '.join(context_parts)})" if context_parts else ""

        summary = (
            f"{_SYNTHETIC_LABEL} for '{title}'{context}: illustrative {severity.value} "
            f"incident in '{category}'. No real model inference, log inspection or verified "
            "evidence analysis was performed."
        )
        cause = (
            "Illustrative synthetic hypothesis only: a configuration or dependency issue "
            f"could affect {service or 'the reported system'} during this {severity.value} "
            f"'{category}' incident. This is not a diagnosed root cause."
        )
        if logs_supplied:
            evidence = (
                f"{_SYNTHETIC_LABEL}: placeholder evidence, not derived from or verified "
                "against the supplied raw logs. This mock provider ignores and does not "
                "analyse log content."
            )
        else:
            evidence = (
                f"{_SYNTHETIC_LABEL}: placeholder evidence only; no raw logs were supplied "
                "and no real model analysis or evidence verification was performed."
            )

        affected = service or "the affected service"
        diagnostic_steps = [
            f"{_SYNTHETIC_LABEL} step: inspect read-only health, error-rate and deployment "
            f"history for {affected}.",
            f"{_SYNTHETIC_LABEL} step: collect timestamps and configuration details from "
            "the incident window for human review; do not run destructive commands.",
        ]
        recommended_actions = [
            f"{_SYNTHETIC_LABEL} recommendation: compare the current configuration with the "
            "last known good revision before changing anything.",
            f"{_SYNTHETIC_LABEL} recommendation: review read-only dashboards and change "
            "records, and agree any mitigation or rollback plan with the service owner "
            "before acting.",
        ]

        missing_information: list[str] = []
        if not service:
            missing_information.append("Affected service or source system (not supplied).")
        if not environment:
            missing_information.append("Deployment environment (not supplied).")
        if not logs_supplied:
            missing_information.append(
                "Raw logs or error output from the incident window (not supplied)."
            )
        missing_information.append(
            "Verified telemetry, deployment history and change records (not supplied to this "
            "mock provider)."
        )

        escalation_required = severity in {
            Severity.CRITICAL,
            Severity.HIGH,
            Severity.UNKNOWN,
        }

        uncertainty_notes = [
            f"{_SYNTHETIC_LABEL}; this is not real AI inference and must not be used as "
            "evaluation evidence.",
            "The mock provider uses deterministic templates and does not inspect, verify or "
            "analyse raw log content.",
        ]
        if logs_supplied:
            uncertainty_notes.append(
                "Raw logs were supplied with the incident but were deliberately ignored by "
                "this mock provider."
            )
        else:
            uncertainty_notes.append(
                "No raw logs were supplied, so the illustrative hypothesis cannot reference "
                "observed evidence."
            )
        if not service or not environment:
            uncertainty_notes.append(
                "Some incident context fields were missing; the illustrative output is "
                "limited to the supplied data."
            )

        return TriageResult(
            incident_category=category,
            severity=severity,
            summary=summary,
            probable_root_causes=[
                ProbableRootCause(
                    cause=cause,
                    evidence=evidence,
                    confidence=Confidence.LOW,
                )
            ],
            diagnostic_steps=diagnostic_steps,
            recommended_actions=recommended_actions,
            missing_information=missing_information,
            escalation_required=escalation_required,
            uncertainty_notes=uncertainty_notes,
        )

    async def aclose(self) -> None:
        return None
