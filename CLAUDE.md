# CLAUDE.md — Automated PR Reviewer Agent

## What this project is

An AI-powered pull request review system for Azure DevOps. When a developer opens or updates a PR, an ADO webhook fires to a FastAPI endpoint. An async orchestrator spawns four specialist Claude agents in parallel — Security, Style, Complexity, and Logic — and posts structured, actionable findings as inline comments directly on the PR thread, with an overall approve/request-changes vote, in under 60 seconds.

This is a production service deployed on Azure App Service, built for the Health Intelligence Platform DevOps team at Deloitte.

---

## Repository layout

```
pr_reviewer/
├── main.py               # FastAPI app factory, webhook router, HMAC validation
├── orchestrator.py       # asyncio.gather() orchestration, result merging
├── models.py             # Pydantic v2 data models (Finding, FindingsReport, enums)
├── ado_client.py         # Azure DevOps REST API wrapper (diff fetch, comment post, vote)
├── secrets.py            # Azure Key Vault client, Managed Identity auth
├── telemetry.py          # Azure Monitor custom metrics emitter
└── agents/
    ├── base.py           # BaseAgent abstract class, shared Claude API call logic
    ├── security.py       # Security agent + system prompt
    ├── style.py          # Style agent + system prompt
    ├── complexity.py     # Complexity agent + system prompt
    └── logic.py          # Logic agent + system prompt
tests/
├── conftest.py           # Shared fixtures, mock ADO client, mock Claude responses
├── test_orchestrator.py
├── test_agents.py
├── test_ado_client.py
└── test_models.py
Dockerfile                # Multi-stage build (python:3.11-slim)
pyproject.toml            # Dependencies, ruff, mypy, pytest config
.env.example              # Env var template — no secrets
```

---

## Core data models (models.py)

All agents return findings as `list[Finding]`. The orchestrator merges them into a `FindingsReport`.

```python
class AgentType(str, Enum):
    SECURITY = "SECURITY"
    STYLE = "STYLE"
    COMPLEXITY = "COMPLEXITY"
    LOGIC = "LOGIC"

class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"

class Verdict(str, Enum):
    APPROVED = "APPROVED"
    NEEDS_CHANGES = "NEEDS_CHANGES"

class Finding(BaseModel):
    file_path: str
    line_number: int | None = None
    agent: AgentType
    severity: Severity
    title: str
    description: str
    remediation: str
    owasp_category: str | None = None   # Security agent only
    confidence: float                    # 0.0 – 1.0

class FindingsReport(BaseModel):
    pr_id: int
    findings: list[Finding]
    verdict: Verdict
    severity_score: int                  # Critical=100, High=30, Medium=10, Low=1
    review_duration_ms: int
    total_tokens_used: int
```

---

## Request flow (end-to-end)

1. ADO fires webhook → `POST /api/v1/review`
2. FastAPI validates HMAC-SHA256 signature using `WEBHOOK_HMAC_SECRET` from Key Vault
3. Orchestrator fetches PR diff via ADO REST API (`Git.GetPullRequestIterationChanges`)
4. `asyncio.gather()` spawns Security, Style, Complexity, Logic agents simultaneously
5. Each agent calls Claude API with its system prompt + diff, returns `list[Finding]`
6. Result merger aggregates findings, computes `severity_score`, determines `Verdict`
7. ADO commenter posts inline comments (per file/line) and a summary thread comment
8. ADO vote set: `NEEDS_CHANGES` if any Critical finding, else `APPROVED`
9. Telemetry (latency, token count, finding counts by severity) emitted to Azure Monitor

---

## Environment variables

All secrets come from Azure Key Vault via Managed Identity. Never hardcode or read from .env in production.

| Variable | Source | Description |
|---|---|---|
| `ADO_ORGANIZATION_URL` | Key Vault | `https://dev.azure.com/{org}` |
| `ADO_PROJECT` | Key Vault | ADO project name |
| `ADO_PAT` | Key Vault | Personal Access Token (Code Read + PR Write scopes) |
| `CLAUDE_API_KEY` | Key Vault | Anthropic API key |
| `WEBHOOK_HMAC_SECRET` | Key Vault | Shared secret for HMAC-SHA256 webhook validation |
| `SEVERITY_BLOCK_THRESHOLD` | App config | Minimum severity to trigger NEEDS_CHANGES (default: `CRITICAL`) |
| `MAX_DIFF_TOKENS` | App config | Token limit per agent diff input (default: `8000`) |
| `CLAUDE_MODEL` | App config | Claude model ID (default: `claude-sonnet-4-6`) |

Local development: copy `.env.example` to `.env` and fill in test values. `secrets.py` falls back to `os.getenv()` when not running on Azure.

---

## Agent system prompts

Each agent in `agents/{name}.py` has a `SYSTEM_PROMPT` constant at the top of the file. Do not inline prompts inside functions — keep them as module-level constants so they are easy to iterate on.

### Security agent
```
You are a security code reviewer. Analyse the provided code diff for: OWASP Top 10 vulnerabilities, hardcoded secrets and API keys, SQL and command injection patterns, insecure cryptographic usage, and missing input validation. Return findings ONLY as a JSON array. For each finding include: file_path, line_number, severity (CRITICAL/HIGH/MEDIUM/LOW), title, description, remediation, owasp_category, and confidence (0-1). If no issues are found, return an empty array. Do not include explanatory prose outside the JSON.
```

### Style agent
```
You are a code style reviewer. Analyse the provided code diff for: naming convention violations (camelCase for variables, PascalCase for classes), inconsistent import ordering, missing or malformed docstrings, excessive line length (> 120 chars), and unused imports. Skip auto-generated files. Return findings ONLY as a JSON array with fields: file_path, line_number, severity (always LOW), title, description, remediation, and confidence (0-1).
```

### Complexity agent
```
You are a code complexity analyser. For each changed function or method in the diff, estimate cyclomatic complexity (flag if > 10) and cognitive complexity (flag if > 15). Return findings ONLY as a JSON array with fields: file_path, line_number, severity (HIGH if cyclomatic > 20, else MEDIUM), title (include the function name and score), description, and remediation (suggest specific refactor pattern). Confidence should reflect certainty of your complexity estimate.
```

### Logic agent
```
You are a logic and correctness reviewer. Analyse the provided diff for: unguarded null or undefined dereferences, missing error handling on async calls, off-by-one errors in loops and array accesses, unreachable code branches, and incorrect boolean logic. For each finding return: file_path, line_number, severity (CRITICAL if exploitable, HIGH for likely runtime crash, MEDIUM for possible incorrect behaviour, LOW for edge case), title, description, remediation (include a corrected code snippet), and confidence (0-1).
```

---

## Coding conventions

- **Python 3.11+** — use `match/case`, `X | Y` union types, `tomllib` where appropriate
- **Async everywhere** — all I/O (ADO API, Claude API, Key Vault) must use `async/await` with `httpx.AsyncClient`
- **Pydantic v2** — use `model_validate()` not `.parse_obj()`, `model_dump()` not `.dict()`
- **No bare `except`** — always catch specific exceptions; log with structured JSON
- **Type hints required** on all function signatures — `mypy --strict` must pass
- **Ruff** for linting and formatting — config in `pyproject.toml`, line length 120
- **No print statements** — use `logging.getLogger(__name__)` with structured fields
- **Tests required** for every public function — minimum 80% coverage enforced in CI

---

## Key implementation notes

**Diff truncation:** If a PR diff exceeds `MAX_DIFF_TOKENS`, truncate to the first N tokens and append a note: `[DIFF TRUNCATED — {n} tokens exceeded limit]`. Never silently drop content.

**Idempotency:** If the agent is called twice for the same PR iteration (ADO retries), it must not double-post comments. Check for an existing summary comment before posting; update it instead.

**Error handling:** If one agent fails (e.g. Claude API timeout), do not fail the whole review. Return partial results with an error note in the summary comment: `⚠️ Style agent failed — manual review recommended.`

**ADO comment threading:** Post the summary comment first (get its thread ID), then post inline comments as separate threads. Store the summary thread ID in memory for the update-on-retry case.

**Severity scoring:** `severity_score = (critical_count × 100) + (high_count × 30) + (medium_count × 10) + (low_count × 1)`. Verdict is `NEEDS_CHANGES` if `critical_count > 0` OR `severity_score > 200`.

---

## Running locally

```bash
# Install dependencies
pip install -e ".[dev]"

# Set local env vars (Key Vault fallback to os.getenv)
cp .env.example .env
# fill in ADO_PAT, CLAUDE_API_KEY, WEBHOOK_HMAC_SECRET

# Start the server
uvicorn pr_reviewer.main:app --reload --port 8000

# Trigger a test review (replace values)
curl -X POST http://localhost:8000/api/v1/review \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature-256: sha256=<hmac>" \
  -d @tests/fixtures/sample_webhook_payload.json

# Run tests
pytest tests/ -v --cov=pr_reviewer --cov-report=term-missing
```

---

## What NOT to do

- Do not store diff content anywhere — it must not be logged or persisted
- Do not hardcode the Claude model string in agent files — always read from `settings.CLAUDE_MODEL`
- Do not use `requests` — use `httpx.AsyncClient` throughout
- Do not post more than one summary comment per PR iteration — update the existing one
- Do not block the webhook response waiting for review completion — return `202 Accepted` immediately and process async
- Do not skip the HMAC validation — reject all unsigned requests with `401`
