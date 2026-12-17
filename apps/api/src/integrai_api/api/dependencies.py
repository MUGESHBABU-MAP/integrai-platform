"""FastAPI dependency providers."""

from fastapi import Request

from integrai_api.db.mongo import MongoManager


def get_mongo_manager(request: Request) -> MongoManager:
    """Return the MongoDB manager created during application startup."""

    manager: object = getattr(request.app.state, "mongo", None)
    if not isinstance(manager, MongoManager):
        raise RuntimeError("MongoDB manager has not been initialised.")
    return manager
