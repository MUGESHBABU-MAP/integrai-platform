import asyncio
import os

import pytest

from integrai_api.db.mongo import MongoManager

pytestmark = pytest.mark.integration


def test_mongodb_connection_can_be_validated_with_ping() -> None:
    mongodb_uri = os.getenv("INTEGRAI_TEST_MONGODB_URI")
    if not mongodb_uri:
        pytest.skip("INTEGRAI_TEST_MONGODB_URI is not set; skipping live MongoDB test")

    database = os.getenv("INTEGRAI_TEST_MONGODB_DATABASE", "integrai_test")

    async def run_check() -> None:
        manager = MongoManager(
            uri=mongodb_uri,
            database=database,
            connect_timeout_ms=3000,
            server_selection_timeout_ms=3000,
        )
        try:
            await manager.ping()
            assert manager.database.name == database
        finally:
            await manager.close()

    asyncio.run(run_check())
