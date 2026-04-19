# INITIAL.md — Build the Automated PR Reviewer Agent

## What to build

A production-ready AI-powered pull request review service for Azure DevOps. Read `CLAUDE.md` fully before writing any code — it contains the complete architecture, data models, system prompts, coding conventions, and constraints.

---

## Build order

Follow this exact sequence. Complete each phase before moving to the next.

### Phase 1 — Scaffold & models

1. Create `pyproject.toml` with all dependencies listed in CLAUDE.md (fastapi, uvicorn, pydantic v2, anthropic, azure-keyvault-secrets, azure-identity, azure-monitor-opentelemetry, httpx, pytest-asyncio, ruff, mypy).
2. Create `pr_reviewer/__init__.py` (empty).
3. Create `pr_reviewer/models.py` with the exact Pydantic v2 models from CLAUDE.md: `AgentType`, `Severity`, `Verdict`, `Finding`, `FindingsReport`. Add a `Settings` class using `pydantic-settings` that reads all environment variables from CLAUDE.md.
4. Create `.env.example` listing every env var from CLAUDE.md with placeholder values and comments.
5. Verify: `python -c "from pr_reviewer.models import FindingsReport"` must succeed.

### Phase 2 — Secrets & ADO client

6. Create `pr_reviewer/secrets.py`:
   - `get_secret(name: str) -> str` — reads from Azure Key Vault using `DefaultAzureCredential` (Managed Identity on Azure, env var fallback locally).
   - Cache secrets in memory after first fetch; do not call Key Vault on every request.

7. Create `pr_reviewer/ado_client.py` with an `ADOClient` async class using `httpx.AsyncClient`:
   - `get_pr_diff(pr_id: int, repo_id: str) -> str` — calls `GET /{org}/{project}/_apis/git/repositories/{repo}/pullRequests/{pr_id}/iterations/{iter}/changes?api-version=7.1` and returns a formatted diff string.
   - `post_inline_comment(pr_id: int, repo_id: str, file_path: str, line: int, body: str) -> int` — posts an inline thread, returns thread ID.
   - `post_summary_comment(pr_id: int, repo_id: str, body: str) -> int` — posts a PR-level thread, returns thread ID.
   - `update_summary_comment(pr_id: int, repo_id: str, thread_id: int, body: str) -> None` — updates existing thread.
   - `set_vote(pr_id: int, repo_id: str, vote: int) -> None` — sets reviewer vote (10 = approved, -10 = rejected).
   - `get_existing_summary_thread(pr_id: int, repo_id: str) -> int | None` — checks for an existing bot summary thread to support idempotent updates.

### Phase 3 — Agents

8. Create `pr_reviewer/agents/base.py`:
   - `BaseAgent` abstract class with `async def review(self, diff: str) -> list[Finding]`.
   - Shared `_call_claude(system_prompt: str, diff: str) -> list[Finding]` method that calls the Claude API, parses the JSON response, validates each item against the `Finding` model, and handles Claude API errors gracefully (return empty list + log warning, do not raise).
   - Truncate diff to `settings.MAX_DIFF_TOKENS` before sending; append the truncation notice from CLAUDE.md.

9. Create `pr_reviewer/agents/security.py`, `style.py`, `complexity.py`, `logic.py`:
   - Each file has a module-level `SYSTEM_PROMPT` constant (exact text from CLAUDE.md).
   - Each class inherits `BaseAgent` and sets `agent_type: AgentType` and `SYSTEM_PROMPT`.
   - Override `review()` only if agent-specific pre/post processing is needed.

### Phase 4 — Orchestrator

10. Create `pr_reviewer/orchestrator.py`:
    - `async def run_review(pr_id: int, repo_id: str) -> FindingsReport`
    - Fetch diff via `ADOClient`.
    - Use `asyncio.gather()` to run all four agents concurrently; catch individual agent exceptions and record partial failures without aborting.
    - Merge `list[Finding]` from all agents into a single list.
    - Compute `severity_score` and `verdict` using the formula in CLAUDE.md.
    - Return a `FindingsReport` with `review_duration_ms` and `total_tokens_used`.

### Phase 5 — FastAPI app & webhook

11. Create `pr_reviewer/main.py`:
    - FastAPI app with a single `POST /api/v1/review` endpoint.
    - **Return `202 Accepted` immediately** — spawn the review as a background task (`fastapi.BackgroundTasks`).
    - Validate HMAC-SHA256 signature from `X-Hub-Signature-256` header before accepting the request; return `401` on failure.
    - Extract `pr_id` and `repo_id` from the ADO webhook payload.
    - `GET /api/v1/health` endpoint returning `{"status": "ok"}`.
    - `GET /api/v1/review/{pr_id}` endpoint returning the last `FindingsReport` for that PR (store in a simple in-memory dict for now).
    - `POST /api/v1/review/{pr_id}/retry` endpoint that re-triggers the review.

12. Create `pr_reviewer/commenter.py`:
    - `async def post_review(report: FindingsReport, repo_id: str) -> None`
    - Check for an existing summary thread (idempotency).
    - Build a summary comment in markdown: overall verdict badge, finding counts by agent and severity, links to inline comments.
    - Post or update the summary comment.
    - Post each finding with `line_number` as an inline thread comment.
    - Set ADO vote based on verdict.

### Phase 6 — Telemetry

13. Create `pr_reviewer/telemetry.py`:
    - `emit_review_metrics(report: FindingsReport) -> None` — emits custom metrics to Azure Monitor:
      - `pr_reviewer.review_duration_ms`
      - `pr_reviewer.total_tokens_used`
      - `pr_reviewer.findings_critical`, `..._high`, `..._medium`, `..._low`
    - Falls back to structured log output if Azure Monitor connection string is not set (local dev).

### Phase 7 — Tests

14. Create `tests/conftest.py` with:
    - `mock_ado_client` fixture returning a mocked `ADOClient` with sample diff content.
    - `mock_claude_response` fixture returning a valid `list[Finding]` JSON string for each agent type.
    - `sample_webhook_payload` fixture matching the ADO PR created event schema.

15. Write tests for:
    - `test_models.py` — validate `Finding` and `FindingsReport` construction; test severity score formula.
    - `test_agents.py` — test each agent parses Claude's JSON response correctly; test malformed JSON is handled gracefully.
    - `test_orchestrator.py` — test parallel execution; test partial failure (one agent throws) still returns a report.
    - `test_ado_client.py` — test HMAC validation accepts valid and rejects invalid signatures.

### Phase 8 — Containerisation

16. Create `Dockerfile`:
```dockerfile
FROM python:3.11-slim AS builder
WORKDIR /app
COPY pyproject.toml .
RUN pip install --no-cache-dir build && pip install --no-cache-dir .

FROM python:3.11-slim
WORKDIR /app
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY pr_reviewer/ ./pr_reviewer/
CMD ["uvicorn", "pr_reviewer.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

17. Create `tests/fixtures/sample_webhook_payload.json` — a realistic ADO PR created webhook payload with `pullRequestId`, `repository.id`, `lastMergeSourceCommit.commitId`, and `targetRefName`.

---

## Acceptance checklist

Before considering the implementation complete, verify every item:

- [ ] `pytest tests/ -v --cov=pr_reviewer` passes with >= 80% coverage
- [ ] `mypy pr_reviewer/ --strict` reports zero errors
- [ ] `ruff check pr_reviewer/` reports zero violations
- [ ] `POST /api/v1/review` with a valid HMAC returns `202` in < 200ms
- [ ] `POST /api/v1/review` with an invalid HMAC returns `401`
- [ ] All four agents run concurrently (verify with timing log)
- [ ] A single agent failure does not abort the full review
- [ ] Duplicate webhook for the same PR updates the summary comment, does not create a new one
- [ ] Diff exceeding `MAX_DIFF_TOKENS` is truncated with the notice appended
- [ ] No diff content appears in any log output
- [ ] `docker build .` succeeds with no errors

---

## Do not

- Do not create any files not listed in the build order above without first explaining why
- Do not use `requests` — use `httpx.AsyncClient` throughout
- Do not hardcode the Claude model string — read from `settings.CLAUDE_MODEL`
- Do not store secrets in code, `.env` files committed to git, or logs
- Do not block the `/api/v1/review` response waiting for the review — always return `202` immediately
- Do not post more than one summary comment per PR iteration

---

## When you are done

Run the full test suite and show the coverage report. Then curl the `/api/v1/health` endpoint to confirm the server starts. Finally, output a `tree` of the completed project structure so it can be verified against CLAUDE.md.
