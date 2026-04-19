from __future__ import annotations

import hashlib
import hmac
import logging
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response

from pr_reviewer.commenter import post_review
from pr_reviewer.models import FindingsReport, settings
from pr_reviewer.orchestrator import run_review
from pr_reviewer.telemetry import emit_review_metrics

logger = logging.getLogger(__name__)

app = FastAPI(title="PR Reviewer", version="0.1.0")

_reports: dict[int, FindingsReport] = {}


@app.get("/api/v1/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/review", status_code=202)
async def receive_webhook(request: Request, background_tasks: BackgroundTasks) -> dict[str, str]:
    body = await request.body()
    _verify_hmac(request, body)

    payload: dict[str, Any] = await request.json()
    pr_id, repo_id = _extract_ids(payload)

    background_tasks.add_task(_run_and_store, pr_id, repo_id)
    return {"status": "accepted", "pr_id": str(pr_id)}


@app.get("/api/v1/review/{pr_id}")
async def get_report(pr_id: int) -> FindingsReport:
    report = _reports.get(pr_id)
    if report is None:
        raise HTTPException(status_code=404, detail="No report found for this PR")
    return report


@app.post("/api/v1/review/{pr_id}/retry", status_code=202)
async def retry_review(pr_id: int, background_tasks: BackgroundTasks) -> dict[str, str]:
    report = _reports.get(pr_id)
    if report is None:
        raise HTTPException(status_code=404, detail="No report found for this PR — use POST /api/v1/review first")
    # repo_id is not stored; require client to re-send via the normal webhook endpoint
    raise HTTPException(status_code=400, detail="Use POST /api/v1/review with the full webhook payload to retry")


def _verify_hmac(request: Request, body: bytes) -> None:
    signature_header = request.headers.get("X-Hub-Signature-256", "")
    if not signature_header.startswith("sha256="):
        raise HTTPException(status_code=401, detail="Missing HMAC signature")
    expected = hmac.new(
        settings.webhook_hmac_secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    provided = signature_header.removeprefix("sha256=")
    if not hmac.compare_digest(expected, provided):
        raise HTTPException(status_code=401, detail="Invalid HMAC signature")


def _extract_ids(payload: dict[str, Any]) -> tuple[int, str]:
    try:
        pr_id = int(payload["resource"]["pullRequestId"])
        repo_id = str(payload["resource"]["repository"]["id"])
        return pr_id, repo_id
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid webhook payload: {exc}") from exc


async def _run_and_store(pr_id: int, repo_id: str) -> None:
    try:
        report = await run_review(pr_id, repo_id)
        _reports[pr_id] = report
        await post_review(report, repo_id)
        emit_review_metrics(report)
    except Exception as exc:
        logger.error("review_pipeline_failed", extra={"pr_id": pr_id, "error": str(exc)})
