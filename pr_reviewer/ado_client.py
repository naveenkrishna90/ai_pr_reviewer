from __future__ import annotations

import base64
import logging
from typing import Any

import httpx

from pr_reviewer.models import settings

logger = logging.getLogger(__name__)

_BOT_COMMENT_MARKER = "<!-- pr-reviewer-bot-summary -->"


class ADOClient:
    def __init__(self) -> None:
        pat = settings.ado_pat
        token = base64.b64encode(f":{pat}".encode()).decode()
        self._headers = {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json",
        }
        self._base = f"{settings.ado_organization_url}/{settings.ado_project}/_apis"

    async def get_pr_diff(self, pr_id: int, repo_id: str) -> str:
        url = (
            f"{self._base}/git/repositories/{repo_id}/pullRequests/{pr_id}"
            f"/iterations?api-version=7.1"
        )
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url, headers=self._headers)
            resp.raise_for_status()
            iterations: list[dict[str, Any]] = resp.json().get("value", [])

        if not iterations:
            return ""

        latest_iter = iterations[-1]["id"]
        changes_url = (
            f"{self._base}/git/repositories/{repo_id}/pullRequests/{pr_id}"
            f"/iterations/{latest_iter}/changes?api-version=7.1"
        )
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(changes_url, headers=self._headers)
            resp.raise_for_status()
            payload = resp.json()

        return _format_diff(payload)

    async def post_inline_comment(
        self, pr_id: int, repo_id: str, file_path: str, line: int, body: str
    ) -> int:
        url = (
            f"{self._base}/git/repositories/{repo_id}/pullRequests/{pr_id}"
            f"/threads?api-version=7.1"
        )
        thread_payload = {
            "comments": [{"parentCommentId": 0, "content": body, "commentType": 1}],
            "status": "active",
            "threadContext": {
                "filePath": file_path,
                "rightFileEnd": {"line": line, "offset": 1},
                "rightFileStart": {"line": line, "offset": 1},
            },
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, headers=self._headers, json=thread_payload)
            resp.raise_for_status()
            return int(resp.json()["id"])

    async def post_summary_comment(self, pr_id: int, repo_id: str, body: str) -> int:
        url = (
            f"{self._base}/git/repositories/{repo_id}/pullRequests/{pr_id}"
            f"/threads?api-version=7.1"
        )
        thread_payload = {
            "comments": [
                {"parentCommentId": 0, "content": f"{_BOT_COMMENT_MARKER}\n{body}", "commentType": 1}
            ],
            "status": "active",
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, headers=self._headers, json=thread_payload)
            resp.raise_for_status()
            return int(resp.json()["id"])

    async def update_summary_comment(
        self, pr_id: int, repo_id: str, thread_id: int, body: str
    ) -> None:
        url = (
            f"{self._base}/git/repositories/{repo_id}/pullRequests/{pr_id}"
            f"/threads/{thread_id}/comments/1?api-version=7.1"
        )
        payload = {"content": f"{_BOT_COMMENT_MARKER}\n{body}"}
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.patch(url, headers=self._headers, json=payload)
            resp.raise_for_status()

    async def set_vote(self, pr_id: int, repo_id: str, vote: int) -> None:
        import os

        reviewer_id = os.getenv("ADO_REVIEWER_ID", "me")
        url = (
            f"{self._base}/git/repositories/{repo_id}/pullRequests/{pr_id}"
            f"/reviewers/{reviewer_id}?api-version=7.1"
        )
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.put(url, headers=self._headers, json={"vote": vote})
            resp.raise_for_status()

    async def get_existing_summary_thread(self, pr_id: int, repo_id: str) -> int | None:
        url = (
            f"{self._base}/git/repositories/{repo_id}/pullRequests/{pr_id}"
            f"/threads?api-version=7.1"
        )
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url, headers=self._headers)
            resp.raise_for_status()
            threads: list[dict[str, Any]] = resp.json().get("value", [])

        for thread in threads:
            comments: list[dict[str, Any]] = thread.get("comments", [])
            if comments and _BOT_COMMENT_MARKER in comments[0].get("content", ""):
                return int(thread["id"])
        return None


def _format_diff(payload: dict[str, Any]) -> str:
    lines: list[str] = []
    for change in payload.get("changeEntries", []):
        item = change.get("item", {})
        path = item.get("path", "unknown")
        change_type = change.get("changeType", "unknown")
        lines.append(f"--- {path} ({change_type})")
    return "\n".join(lines)
