# PR Reviewer Agent

An AI-powered pull request review service for Azure DevOps. When a developer opens or updates a PR, an ADO webhook triggers four specialist Claude agents in parallel — Security, Style, Complexity, and Logic — which post structured findings as inline comments directly on the PR, with an approve/reject vote, in under 60 seconds.

---

## Prerequisites

- Python 3.11+
- Docker Desktop (for local container testing)
- An Azure DevOps Personal Access Token with **Code Read** and **Pull Request Thread Write** scopes
- An Anthropic API key

---

## Running locally (Python, no Docker)

```bash
# 1. Install dependencies
pip install -e ".[dev]"

# 2. Configure environment
cp .env.example .env
# Edit .env and fill in:
#   ADO_ORGANIZATION_URL, ADO_PROJECT, ADO_PAT, CLAUDE_API_KEY, WEBHOOK_HMAC_SECRET

# 3. Start the server
uvicorn pr_reviewer.main:app --reload --port 8000

# 4. Verify it's running
curl http://localhost:8000/api/v1/health
# → {"status": "ok"}
```

---

## Running locally (Docker)

```bash
# 1. Configure environment
cp .env.example .env
# Edit .env and fill in the required values (see below)

# 2. Build and start
docker compose up --build

# 3. Verify it's running
curl http://localhost:8000/api/v1/health
# → {"status": "ok"}
```

To stop: `docker compose down`

---

## Required environment variables

Copy `.env.example` to `.env` and fill in these values before starting:

| Variable | Description |
|---|---|
| `ADO_ORGANIZATION_URL` | Your ADO org URL, e.g. `https://dev.azure.com/my-org` |
| `ADO_PROJECT` | ADO project name |
| `ADO_PAT` | Personal Access Token (Code Read + PR Thread Write) |
| `CLAUDE_API_KEY` | Anthropic API key (`sk-ant-...`) |
| `WEBHOOK_HMAC_SECRET` | Any secret string — used to sign webhook requests |

These are optional (sensible defaults apply):

| Variable | Default | Description |
|---|---|---|
| `CLAUDE_MODEL` | `claude-sonnet-4-6` | Claude model to use |
| `MAX_DIFF_TOKENS` | `8000` | Token limit per agent |
| `SEVERITY_BLOCK_THRESHOLD` | `CRITICAL` | Minimum severity to trigger NEEDS_CHANGES |

Azure-only (leave blank for local testing):

| Variable | Description |
|---|---|
| `AZURE_KEYVAULT_URL` | Key Vault URL — if set, secrets are read from Key Vault instead of env vars |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | If set, metrics go to Azure Monitor; otherwise logged to stdout |

---

## Triggering a test review

Once the server is running, use the included script to send a signed test webhook:

```bash
python scripts/trigger_review.py --pr-id 42 --repo-id <your-ado-repo-guid>
```

The script reads `WEBHOOK_HMAC_SECRET` from your `.env`, generates a valid HMAC-SHA256 signature, and POSTs a realistic ADO webhook payload to `http://localhost:8000/api/v1/review`.

Options:
```
--pr-id       Pull request ID to review (default: 42)
--repo-id     Azure DevOps repository GUID
--url         Webhook endpoint URL (default: http://localhost:8000/api/v1/review)
```

To find your repository GUID, go to:
`https://dev.azure.com/{org}/{project}/_apis/git/repositories?api-version=7.1`

---

## Configuring the ADO webhook

To have Azure DevOps trigger reviews automatically on new PRs:

1. Go to **Project Settings → Service Hooks → Create subscription**
2. Select **Web Hooks** → trigger on **Pull request created** and **Pull request updated**
3. Set the URL to your service endpoint: `https://<your-host>/api/v1/review`
4. Under **Resource details**, set the HMAC secret to match your `WEBHOOK_HMAC_SECRET`
5. Save — ADO will now fire the webhook on every PR event

---

## API endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/health` | Health check |
| `POST` | `/api/v1/review` | Receive ADO webhook — returns `202` immediately |
| `GET` | `/api/v1/review/{pr_id}` | Retrieve the last findings report for a PR |

---

## Running tests

```bash
pytest tests/ -v --cov=pr_reviewer --cov-report=term-missing
```

---

## Project structure

```
pr_reviewer/
├── main.py            # FastAPI app, webhook endpoint, HMAC validation
├── orchestrator.py    # Parallel agent execution with asyncio.gather()
├── commenter.py       # Posts/updates PR comments and sets ADO vote
├── models.py          # Pydantic v2 models and Settings
├── ado_client.py      # Azure DevOps REST API wrapper
├── secrets.py         # Key Vault client with local env var fallback
├── telemetry.py       # Azure Monitor metrics (stdout fallback locally)
└── agents/
    ├── base.py        # BaseAgent, Claude API call, JSON parsing
    ├── security.py    # OWASP Top 10, secrets, injection patterns
    ├── style.py       # Naming, imports, docstrings, line length
    ├── complexity.py  # Cyclomatic and cognitive complexity
    └── logic.py       # Null dereferences, error handling, off-by-one
scripts/
└── trigger_review.py  # Send a signed test webhook from the command line
tests/
├── conftest.py
├── fixtures/sample_webhook_payload.json
└── test_*.py
Dockerfile
docker-compose.yml
pyproject.toml
.env.example
```
