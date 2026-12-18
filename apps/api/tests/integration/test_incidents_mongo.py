import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from integrai_api.db.mongo import MongoManager
from integrai_api.repositories.incidents import MongoIncidentRepository
from integrai_api.schemas.incident import (
    Confidence,
    IncidentStatus,
    ProbableRootCause,
    Severity,
    StoredIncident,
    TriageResult,
    TriageState,
    TriageStatus,
)

pytestmark = pytest.mark.integration


def _truncate_to_milliseconds(value: datetime) -> datetime:
    """Match MongoDB/BSON millisecond timestamp precision."""
    return value.replace(microsecond=(value.microsecond // 1000) * 1000)


def test_incident_repository_round_trip_and_tenant_isolation_in_live_mongodb() -> None:
    mongodb_uri = os.getenv("INTEGRAI_TEST_MONGODB_URI")
    if not mongodb_uri:
        pytest.skip("INTEGRAI_TEST_MONGODB_URI is not set; skipping live MongoDB test")

    database_name = os.getenv("INTEGRAI_TEST_MONGODB_DATABASE", "integrai_test")

    async def run_check() -> None:
        manager = MongoManager(
            uri=mongodb_uri,
            database=database_name,
            connect_timeout_ms=3000,
            server_selection_timeout_ms=3000,
        )
        repository = MongoIncidentRepository(manager.database)
        tenant_a = f"test-a-{uuid4().hex}"
        tenant_b = f"test-b-{uuid4().hex}"
        incident_id = str(uuid4())
        now = datetime.now(UTC)
        incident = StoredIncident(
            id=incident_id,
            tenant_id=tenant_a,
            title="Live MongoDB incident",
            description="Verifies tenant-scoped persistence against a real MongoDB instance.",
            category="Datastore / Connectivity",
            severity=Severity.MEDIUM,
            service="integrai-api",
            environment="test",
            raw_logs="2026-12-17T09:00:00Z ERROR message processing failed\nretry scheduled",
            status=IncidentStatus.OPEN,
            created_at=now,
            updated_at=now,
            triage=TriageState(
                status=TriageStatus.UNAVAILABLE,
                provider="unavailable",
                model=None,
                reason="No trained model or verified inference endpoint is configured.",
            ),
        )
        try:
            await repository.ensure_indexes()
            stored = await repository.create(incident)
            assert stored.id == incident.id

            loaded = await repository.get_for_tenant(tenant_a, incident_id)
            assert loaded is not None
            assert loaded.id == incident.id
            assert loaded.tenant_id == tenant_a
            assert loaded.raw_logs == incident.raw_logs
            assert loaded.triage.status is TriageStatus.UNAVAILABLE

            assert await repository.get_for_tenant(tenant_b, incident_id) is None
            assert [item.id for item in await repository.list_for_tenant(tenant_a)] == [incident_id]
            assert await repository.list_for_tenant(tenant_b) == []

            updated_at = now + timedelta(seconds=1)
            updated_triage = TriageState(
                status=TriageStatus.COMPLETED,
                provider="mock",
                model="mock-incident-triage-v1",
                synthetic=True,
                result=TriageResult(
                    incident_category="Datastore / Connectivity",
                    severity=Severity.MEDIUM,
                    summary="Illustrative synthetic triage for repository update verification.",
                    probable_root_causes=[
                        ProbableRootCause(
                            cause="Illustrative synthetic cause",
                            evidence="Illustrative synthetic placeholder evidence.",
                            confidence=Confidence.LOW,
                        )
                    ],
                    diagnostic_steps=["Illustrative synthetic diagnostic step"],
                    recommended_actions=["Illustrative synthetic recommendation"],
                    missing_information=["Illustrative synthetic missing information"],
                    escalation_required=False,
                    uncertainty_notes=["Illustrative synthetic uncertainty note"],
                ),
            )
            assert (
                await repository.update_triage(tenant_b, incident_id, updated_triage, updated_at)
                is None
            )
            still_unavailable = await repository.get_for_tenant(tenant_a, incident_id)
            assert still_unavailable is not None
            assert still_unavailable.triage.status is TriageStatus.UNAVAILABLE

            updated = await repository.update_triage(
                tenant_a, incident_id, updated_triage, updated_at
            )
            assert updated is not None
            assert updated.id == incident_id
            assert updated.tenant_id == tenant_a
            assert updated.triage == updated_triage
            # MongoDB/BSON stores timestamps at millisecond precision, so compare against
            # the millisecond-truncated value while still requiring a one-second update.
            assert updated.updated_at == _truncate_to_milliseconds(updated_at)
            reloaded = await repository.get_for_tenant(tenant_a, incident_id)
            assert reloaded is not None
            assert reloaded.triage == updated_triage
            assert reloaded.updated_at == _truncate_to_milliseconds(updated_at)
            assert await repository.get_for_tenant(tenant_b, incident_id) is None

            indexes = await manager.database["incidents"].index_information()
            assert {"tenant_created_at", "tenant_incident_id"} <= indexes.keys()
        finally:
            await manager.database["incidents"].delete_many(
                {"tenant_id": {"$in": [tenant_a, tenant_b]}}
            )
            await manager.close()

    asyncio.run(run_check())
