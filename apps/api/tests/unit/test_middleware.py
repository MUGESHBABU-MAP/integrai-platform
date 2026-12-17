import io
import json
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from integrai_api.core.logging import JsonFormatter


def _attach_memory_handler(stream: io.StringIO) -> logging.Handler:
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter(service="integrai-api", environment="test"))
    logging.getLogger().addHandler(handler)
    return handler


def test_response_includes_unique_request_ids(client: TestClient) -> None:
    first = client.get("/health/live")
    second = client.get("/health/live")

    first_id = first.headers["X-Request-ID"]
    second_id = second.headers["X-Request-ID"]

    assert first_id
    assert second_id
    assert first_id != second_id


def test_access_log_is_json_and_excludes_query_string_and_headers(app: FastAPI) -> None:
    stream = io.StringIO()
    handler = _attach_memory_handler(stream)
    try:
        with TestClient(app) as client:
            response = client.get(
                "/health/live?token=must-not-be-logged",
                headers={"Authorization": "Bearer must-not-be-logged"},
            )
    finally:
        logging.getLogger().removeHandler(handler)
        handler.close()

    assert response.status_code == 200
    records = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
    access_records = [record for record in records if record.get("event") == "request_completed"]

    assert len(access_records) == 1
    access = access_records[0]
    assert access["request_id"] == response.headers["X-Request-ID"]
    assert access["method"] == "GET"
    assert access["path"] == "/health/live"
    assert access["status_code"] == 200
    assert isinstance(access["duration_ms"], float)
    assert access["logger"] == "integrai.access"
    assert "must-not-be-logged" not in json.dumps(records)
