"""Tenant-scoped incident persistence."""

import asyncio
from datetime import datetime
from typing import Any, Protocol

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from integrai_api.schemas.incident import StoredIncident, TriageState


class IncidentStorageError(Exception):
    """Raised when incident persistence fails in a way safe to report as 503."""


class IncidentRepository(Protocol):
    """Tenant-scoped repository contract consumed by the incident service."""

    async def create(self, incident: StoredIncident) -> StoredIncident:
        """Persist a new incident and return it."""

        ...

    async def list_for_tenant(self, tenant_id: str) -> list[StoredIncident]:
        """Return incidents for one tenant, newest first."""

        ...

    async def get_for_tenant(self, tenant_id: str, incident_id: str) -> StoredIncident | None:
        """Return one tenant-owned incident or ``None`` when it is not visible."""

        ...

    async def update_triage(
        self,
        tenant_id: str,
        incident_id: str,
        triage: TriageState,
        updated_at: datetime,
    ) -> StoredIncident | None:
        """Replace one tenant-owned incident's triage state and updated timestamp."""

        ...


class MongoIncidentRepository:
    """MongoDB implementation that always filters by server-derived tenant ID."""

    COLLECTION_NAME = "incidents"

    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._collection = database[self.COLLECTION_NAME]
        self._indexes_ensured = False
        self._index_lock = asyncio.Lock()

    async def ensure_indexes(self) -> None:
        """Create tenant-leading indexes used by incident queries."""

        if self._indexes_ensured:
            return
        async with self._index_lock:
            if self._indexes_ensured:
                return
            try:
                await self._collection.create_index(
                    [("tenant_id", 1), ("created_at", -1)],
                    name="tenant_created_at",
                )
                await self._collection.create_index(
                    [("tenant_id", 1), ("_id", 1)],
                    name="tenant_incident_id",
                )
            except PyMongoError as exc:
                raise IncidentStorageError("Could not prepare incident storage.") from exc
            self._indexes_ensured = True

    @staticmethod
    def _to_document(incident: StoredIncident) -> dict[str, Any]:
        document = incident.model_dump(mode="python")
        document["_id"] = document.pop("id")
        return document

    @staticmethod
    def _from_document(document: dict[str, Any]) -> StoredIncident:
        payload = dict(document)
        payload["id"] = payload.pop("_id")
        return StoredIncident.model_validate(payload)

    async def create(self, incident: StoredIncident) -> StoredIncident:
        await self.ensure_indexes()
        try:
            await self._collection.insert_one(self._to_document(incident))
        except PyMongoError as exc:
            raise IncidentStorageError("Could not store the incident.") from exc
        return incident

    async def list_for_tenant(self, tenant_id: str) -> list[StoredIncident]:
        await self.ensure_indexes()
        try:
            cursor = self._collection.find({"tenant_id": tenant_id}).sort(
                [("created_at", -1), ("_id", 1)]
            )
            documents = await cursor.to_list(length=200)
        except PyMongoError as exc:
            raise IncidentStorageError("Could not list incidents.") from exc
        return [self._from_document(document) for document in documents]

    async def get_for_tenant(self, tenant_id: str, incident_id: str) -> StoredIncident | None:
        await self.ensure_indexes()
        try:
            document = await self._collection.find_one({"tenant_id": tenant_id, "_id": incident_id})
        except PyMongoError as exc:
            raise IncidentStorageError("Could not load the incident.") from exc
        return self._from_document(document) if document is not None else None

    async def update_triage(
        self,
        tenant_id: str,
        incident_id: str,
        triage: TriageState,
        updated_at: datetime,
    ) -> StoredIncident | None:
        await self.ensure_indexes()
        try:
            document = await self._collection.find_one_and_update(
                {"tenant_id": tenant_id, "_id": incident_id},
                {"$set": {"triage": triage.model_dump(mode="python"), "updated_at": updated_at}},
                return_document=ReturnDocument.AFTER,
            )
        except PyMongoError as exc:
            raise IncidentStorageError("Could not update incident triage.") from exc
        return self._from_document(document) if document is not None else None
