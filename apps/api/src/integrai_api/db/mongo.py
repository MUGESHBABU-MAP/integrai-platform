"""MongoDB client lifecycle and connectivity validation."""

from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase


class MongoManager:
    """Own an asynchronous MongoDB client for the lifetime of the application."""

    def __init__(
        self,
        *,
        uri: str,
        database: str,
        connect_timeout_ms: int,
        server_selection_timeout_ms: int,
    ) -> None:
        self._client: AsyncMongoClient[dict[str, Any]] = AsyncMongoClient(
            uri,
            appname="integrai-api",
            connectTimeoutMS=connect_timeout_ms,
            serverSelectionTimeoutMS=server_selection_timeout_ms,
            tz_aware=True,
        )
        self._database: AsyncDatabase[dict[str, Any]] = self._client[database]

    @property
    def database(self) -> AsyncDatabase[dict[str, Any]]:
        """Return the configured application database."""

        return self._database

    async def ping(self) -> None:
        """Validate that the deployment is reachable and accepting commands."""

        await self._client.admin.command("ping")

    async def close(self) -> None:
        """Close the client and release its resources."""

        await self._client.close()
