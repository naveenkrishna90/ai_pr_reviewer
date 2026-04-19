from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest

from pr_reviewer import secrets as secrets_module
from pr_reviewer.secrets import get_secret


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    secrets_module._cache.clear()


def test_get_secret_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MY_SECRET", "env-value")
    monkeypatch.delenv("AZURE_KEYVAULT_URL", raising=False)
    assert get_secret("MY_SECRET") == "env-value"


def test_get_secret_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CACHED_VAL", "first")
    monkeypatch.delenv("AZURE_KEYVAULT_URL", raising=False)
    first = get_secret("CACHED_VAL")
    monkeypatch.setenv("CACHED_VAL", "second")
    second = get_secret("CACHED_VAL")
    assert first == second == "first"


def test_get_secret_missing_returns_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TOTALLY_MISSING_KEY_XYZ", raising=False)
    monkeypatch.delenv("AZURE_KEYVAULT_URL", raising=False)
    assert get_secret("TOTALLY_MISSING_KEY_XYZ") == ""


def test_get_secret_skips_keyvault_when_url_not_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AZURE_KEYVAULT_URL", raising=False)
    monkeypatch.setenv("SOME_SECRET", "direct")
    with patch("pr_reviewer.secrets._fetch_from_keyvault") as mock_fetch:
        value = get_secret("SOME_SECRET")
    mock_fetch.assert_not_called()
    assert value == "direct"


def test_get_secret_falls_back_to_env_on_keyvault_miss(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AZURE_KEYVAULT_URL", "https://fake.vault.azure.net/")
    monkeypatch.setenv("FALLBACK_KEY", "fallback-value")
    with patch("pr_reviewer.secrets._fetch_from_keyvault", return_value=None):
        value = get_secret("FALLBACK_KEY")
    assert value == "fallback-value"
