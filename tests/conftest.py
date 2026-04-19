from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from pr_reviewer.models import AgentType, Finding, Severity


@pytest.fixture()
def sample_finding() -> Finding:
    return Finding(
        file_path="src/app.py",
        line_number=42,
        agent=AgentType.SECURITY,
        severity=Severity.HIGH,
        title="Hardcoded secret",
        description="API key found in source code.",
        remediation="Move to environment variable.",
        owasp_category="A02:2021",
        confidence=0.95,
    )


@pytest.fixture()
def sample_findings(sample_finding: Finding) -> list[Finding]:
    return [
        sample_finding,
        Finding(
            file_path="src/utils.py",
            line_number=10,
            agent=AgentType.STYLE,
            severity=Severity.LOW,
            title="Missing docstring",
            description="Function lacks a docstring.",
            remediation="Add a docstring.",
            confidence=0.8,
        ),
        Finding(
            file_path="src/api.py",
            line_number=99,
            agent=AgentType.COMPLEXITY,
            severity=Severity.MEDIUM,
            title="High cyclomatic complexity: process_data (12)",
            description="Function exceeds complexity threshold.",
            remediation="Extract helper functions.",
            confidence=0.9,
        ),
    ]


@pytest.fixture()
def mock_claude_security_response() -> str:
    findings = [
        {
            "file_path": "src/app.py",
            "line_number": 42,
            "severity": "HIGH",
            "title": "Hardcoded secret",
            "description": "API key found in source code.",
            "remediation": "Move to environment variable.",
            "owasp_category": "A02:2021",
            "confidence": 0.95,
        }
    ]
    return json.dumps(findings)


@pytest.fixture()
def mock_claude_empty_response() -> str:
    return "[]"


@pytest.fixture()
def mock_ado_client() -> MagicMock:
    client = MagicMock()
    client.get_pr_diff = AsyncMock(return_value="--- src/app.py (edit)\n+++ new code here")
    client.post_summary_comment = AsyncMock(return_value=1)
    client.update_summary_comment = AsyncMock(return_value=None)
    client.post_inline_comment = AsyncMock(return_value=2)
    client.get_existing_summary_thread = AsyncMock(return_value=None)
    client.set_vote = AsyncMock(return_value=None)
    return client


@pytest.fixture()
def sample_webhook_payload() -> dict[str, Any]:
    fixture_path = Path(__file__).parent / "fixtures" / "sample_webhook_payload.json"
    return json.loads(fixture_path.read_text())
