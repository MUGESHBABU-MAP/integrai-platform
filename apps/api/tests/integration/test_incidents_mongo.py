import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from integrai_api.db.mongo import MongoManager
from integrai_api.repositories.incidents import MongoIncidentRepository
from integrai_api.schemas.incident import (
    IncidentStatus,
    Severity,
    StoredIncident,
    TriageState,
    TriageStatus,
)

pytestmark = pytest.mark.integration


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
            assert loaded.triage.status is TriageStatus.UNAVAILABLE

            assert await repository.get_for_tenant(tenant_b, incident_id) is None
            assert [item.id for item in await repository.list_for_tenant(tenant_a)] == [incident_id]
            assert await repository.list_for_tenant(tenant_b) == []

            indexes = await manager.database["incidents"].index_information()
            assert {"tenant_created_at", "tenant_incident_id"} <= indexes.keys()
        finally:
            await manager.database["incidents"].delete_many(
                {"tenant_id": {"$in": [tenant_a, tenant_b]}}
            )
            await manager.close()

    asyncio.run(run_check())
