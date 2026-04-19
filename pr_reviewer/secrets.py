from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

_cache: dict[str, str] = {}


def get_secret(name: str) -> str:
    """Return secret from Azure Key Vault (cached) or fall back to env var."""
    if name in _cache:
        return _cache[name]

    keyvault_url = os.getenv("AZURE_KEYVAULT_URL", "")
    if keyvault_url:
        value = _fetch_from_keyvault(keyvault_url, name)
        if value is not None:
            _cache[name] = value
            return value
        logger.warning("secret_not_in_keyvault", extra={"secret_name": name})

    env_key = name.upper().replace("-", "_")
    value = os.getenv(env_key, "")
    if value:
        _cache[name] = value
        return value

    logger.warning("secret_not_found", extra={"secret_name": name})
    return ""


def _fetch_from_keyvault(vault_url: str, name: str) -> str | None:
    try:
        from azure.identity import DefaultAzureCredential
        from azure.keyvault.secrets import SecretClient

        client = SecretClient(vault_url=vault_url, credential=DefaultAzureCredential())
        secret = client.get_secret(name)
        return secret.value or None
    except Exception as exc:
        logger.warning("keyvault_fetch_failed", extra={"secret_name": name, "error": str(exc)})
        return None
