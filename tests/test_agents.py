from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from pr_reviewer.agents.base import _parse_findings, _truncate_diff
from pr_reviewer.agents.security import SecurityAgent
from pr_reviewer.agents.style import StyleAgent
from pr_reviewer.models import AgentType, Severity


def test_parse_findings_valid(mock_claude_security_response: str) -> None:
    findings = _parse_findings(mock_claude_security_response, AgentType.SECURITY)
    assert len(findings) == 1
    assert findings[0].severity == Severity.HIGH
    assert findings[0].agent == AgentType.SECURITY


def test_parse_findings_empty() -> None:
    findings = _parse_findings("[]", AgentType.STYLE)
    assert findings == []


def test_parse_findings_malformed_json() -> None:
    findings = _parse_findings("not json at all", AgentType.LOGIC)
    assert findings == []


def test_parse_findings_strips_code_fence() -> None:
    raw = "```json\n[]\n```"
    findings = _parse_findings(raw, AgentType.SECURITY)
    assert findings == []


def test_parse_findings_invalid_item_skipped() -> None:
    data = json.dumps([{"file_path": "f.py", "confidence": "not_a_float"}])
    findings = _parse_findings(data, AgentType.SECURITY)
    assert findings == []


def test_parse_findings_non_list_response() -> None:
    findings = _parse_findings('{"key": "value"}', AgentType.SECURITY)
    assert findings == []


def test_truncate_diff_within_limit() -> None:
    diff = "a " * 100
    result = _truncate_diff(diff, 8000)
    assert result == diff


def test_truncate_diff_exceeds_limit() -> None:
    diff = "word " * 10000
    result = _truncate_diff(diff, 100)
    assert "[DIFF TRUNCATED" in result
    assert len(result.split()) < 10000


@pytest.mark.asyncio
async def test_security_agent_calls_claude(mock_claude_security_response: str) -> None:
    agent = SecurityAgent()
    mock_message = MagicMock()
    mock_message.content = [MagicMock(text=mock_claude_security_response)]
    mock_message.usage.input_tokens = 100
    mock_message.usage.output_tokens = 50

    with patch.object(agent._client.messages, "create", new=AsyncMock(return_value=mock_message)):
        findings = await agent.review("some diff content")

    assert len(findings) == 1
    assert findings[0].agent == AgentType.SECURITY


@pytest.mark.asyncio
async def test_agent_handles_claude_api_error() -> None:
    import anthropic

    agent = StyleAgent()
    with patch.object(
        agent._client.messages,
        "create",
        new=AsyncMock(side_effect=anthropic.APIError("timeout", request=MagicMock(), body=None)),
    ):
        findings = await agent.review("some diff")

    assert findings == []


@pytest.mark.asyncio
async def test_agent_tokens_accumulated(mock_claude_security_response: str) -> None:
    agent = SecurityAgent()
    mock_message = MagicMock()
    mock_message.content = [MagicMock(text=mock_claude_security_response)]
    mock_message.usage.input_tokens = 200
    mock_message.usage.output_tokens = 80

    with patch.object(agent._client.messages, "create", new=AsyncMock(return_value=mock_message)):
        await agent.review("diff")

    assert agent.total_tokens == 280
