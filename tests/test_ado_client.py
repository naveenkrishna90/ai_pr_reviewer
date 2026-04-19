from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from pr_reviewer.main import app
from pr_reviewer.models import settings


def _make_signature(body: bytes, secret: str) -> str:
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={sig}"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def webhook_body(sample_webhook_payload: dict) -> bytes:  # type: ignore[type-arg]
    return json.dumps(sample_webhook_payload).encode()


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_valid_hmac_returns_202(client: TestClient, webhook_body: bytes) -> None:
    sig = _make_signature(webhook_body, settings.webhook_hmac_secret or "test-secret")
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(settings, "webhook_hmac_secret", "test-secret")
        resp = client.post(
            "/api/v1/review",
            content=webhook_body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": _make_signature(webhook_body, "test-secret"),
            },
        )
    assert resp.status_code == 202


def test_invalid_hmac_returns_401(client: TestClient, webhook_body: bytes) -> None:
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(settings, "webhook_hmac_secret", "test-secret")
        resp = client.post(
            "/api/v1/review",
            content=webhook_body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": "sha256=invalidsignature",
            },
        )
    assert resp.status_code == 401


def test_missing_signature_returns_401(client: TestClient, webhook_body: bytes) -> None:
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(settings, "webhook_hmac_secret", "test-secret")
        resp = client.post(
            "/api/v1/review",
            content=webhook_body,
            headers={"Content-Type": "application/json"},
        )
    assert resp.status_code == 401


def test_get_report_not_found(client: TestClient) -> None:
    resp = client.get("/api/v1/review/99999")
    assert resp.status_code == 404
