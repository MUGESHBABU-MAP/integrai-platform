"""ASGI entry point for ``uvicorn integrai_api.main:app``."""

from integrai_api.app import create_app

app = create_app()
