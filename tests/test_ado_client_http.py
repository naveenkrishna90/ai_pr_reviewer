from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
import respx

from pr_reviewer.ado_client import ADOClient, _format_diff
from pr_reviewer.models import settings


@pytest.fixture(autouse=True)
def patch_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "ado_organization_url", "https://dev.azure.com/my-org")
    monkeypatch.setattr(settings, "ado_project", "my-project")
    monkeypatch.setattr(settings, "ado_pat", "fake-pat")


def test_format_diff_empty() -> None:
    result = _format_diff({})
    assert result == ""


def test_format_diff_with_entries() -> None:
    payload = {
        "changeEntries": [
            {"item": {"path": "src/app.py"}, "changeType": "edit"},
            {"item": {"path": "src/utils.py"}, "changeType": "add"},
        ]
    }
    result = _format_diff(payload)
    assert "src/app.py" in result
    assert "edit" in result
    assert "src/utils.py" in result


@pytest.mark.asyncio
async def test_get_pr_diff_no_iterations() -> None:
    client = ADOClient()
    with respx.mock:
        respx.get(
            "https://dev.azure.com/my-org/my-project/_apis/git/repositories/repo-1/pullRequests/42/iterations"
        ).mock(return_value=httpx.Response(200, json={"value": []}))
        result = await client.get_pr_diff(42, "repo-1")
    assert result == ""


@pytest.mark.asyncio
async def test_get_pr_diff_with_changes() -> None:
    client = ADOClient()
    with respx.mock:
        respx.get(
            "https://dev.azure.com/my-org/my-project/_apis/git/repositories/repo-1/pullRequests/42/iterations",
            params={"api-version": "7.1"},
        ).mock(return_value=httpx.Response(200, json={"value": [{"id": 1}]}))
        respx.get(
            "https://dev.azure.com/my-org/my-project/_apis/git/repositories/repo-1/pullRequests/42/iterations/1/changes",
            params={"api-version": "7.1"},
        ).mock(
            return_value=httpx.Response(
                200,
                json={"changeEntries": [{"item": {"path": "src/main.py"}, "changeType": "edit"}]},
            )
        )
        result = await client.get_pr_diff(42, "repo-1")
    assert "src/main.py" in result


@pytest.mark.asyncio
async def test_post_summary_comment() -> None:
    client = ADOClient()
    with respx.mock:
        respx.post(
            "https://dev.azure.com/my-org/my-project/_apis/git/repositories/repo-1/pullRequests/42/threads",
            params={"api-version": "7.1"},
        ).mock(return_value=httpx.Response(200, json={"id": 99}))
        thread_id = await client.post_summary_comment(42, "repo-1", "## Summary")
    assert thread_id == 99


@pytest.mark.asyncio
async def test_get_existing_summary_thread_found() -> None:
    client = ADOClient()
    threads = {
        "value": [
            {"id": 5, "comments": [{"content": "<!-- pr-reviewer-bot-summary -->\n## Review"}]},
            {"id": 6, "comments": [{"content": "a normal comment"}]},
        ]
    }
    with respx.mock:
        respx.get(
            "https://dev.azure.com/my-org/my-project/_apis/git/repositories/repo-1/pullRequests/42/threads",
            params={"api-version": "7.1"},
        ).mock(return_value=httpx.Response(200, json=threads))
        result = await client.get_existing_summary_thread(42, "repo-1")
    assert result == 5


@pytest.mark.asyncio
async def test_get_existing_summary_thread_not_found() -> None:
    client = ADOClient()
    with respx.mock:
        respx.get(
            "https://dev.azure.com/my-org/my-project/_apis/git/repositories/repo-1/pullRequests/42/threads",
            params={"api-version": "7.1"},
        ).mock(return_value=httpx.Response(200, json={"value": []}))
        result = await client.get_existing_summary_thread(42, "repo-1")
    assert result is None


@pytest.mark.asyncio
async def test_post_inline_comment() -> None:
    client = ADOClient()
    with respx.mock:
        respx.post(
            "https://dev.azure.com/my-org/my-project/_apis/git/repositories/repo-1/pullRequests/42/threads",
            params={"api-version": "7.1"},
        ).mock(return_value=httpx.Response(200, json={"id": 77}))
        thread_id = await client.post_inline_comment(42, "repo-1", "src/app.py", 10, "comment body")
    assert thread_id == 77


@pytest.mark.asyncio
async def test_update_summary_comment() -> None:
    client = ADOClient()
    with respx.mock:
        respx.patch(
            "https://dev.azure.com/my-org/my-project/_apis/git/repositories/repo-1/pullRequests/42/threads/5/comments/1",
            params={"api-version": "7.1"},
        ).mock(return_value=httpx.Response(200, json={}))
        await client.update_summary_comment(42, "repo-1", 5, "new body")
