"""In-memory test doubles for API tests."""

from integrai_api.repositories.incidents import IncidentStorageError
from integrai_api.schemas.incident import StoredIncident


class InMemoryIncidentRepository:
    """Tenant-aware in-memory repository mirroring the Mongo repository contract."""

    def __init__(self) -> None:
        self._records: dict[str, StoredIncident] = {}

    async def create(self, incident: StoredIncident) -> StoredIncident:
        stored = incident.model_copy(deep=True)
        self._records[stored.id] = stored
        return stored.model_copy(deep=True)

    async def list_for_tenant(self, tenant_id: str) -> list[StoredIncident]:
        records = [
            incident.model_copy(deep=True)
            for incident in self._records.values()
            if incident.tenant_id == tenant_id
        ]
        records.sort(key=lambda incident: (incident.created_at, incident.id), reverse=True)
        return records

    async def get_for_tenant(self, tenant_id: str, incident_id: str) -> StoredIncident | None:
        incident = self._records.get(incident_id)
        if incident is None or incident.tenant_id != tenant_id:
            return None
        return incident.model_copy(deep=True)

    def stored_records(self) -> list[StoredIncident]:
        """Expose copies for assertions without leaking mutable internals."""

        return [incident.model_copy(deep=True) for incident in self._records.values()]


class FailingIncidentRepository:
    """Repository double that simulates an unavailable datastore."""

    async def create(self, incident: StoredIncident) -> StoredIncident:
        del incident
        raise IncidentStorageError("simulated storage outage")

    async def list_for_tenant(self, tenant_id: str) -> list[StoredIncident]:
        del tenant_id
        raise IncidentStorageError("simulated storage outage")

    async def get_for_tenant(self, tenant_id: str, incident_id: str) -> StoredIncident | None:
        del tenant_id, incident_id
        raise IncidentStorageError("simulated storage outage")
