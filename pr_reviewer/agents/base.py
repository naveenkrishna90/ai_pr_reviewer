from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod

import anthropic

from pr_reviewer.models import AgentType, Finding, settings

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    agent_type: AgentType
    SYSTEM_PROMPT: str

    def __init__(self) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=settings.claude_api_key)
        self._total_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self._total_tokens

    @abstractmethod
    async def review(self, diff: str) -> list[Finding]:
        ...

    async def _call_claude(self, diff: str) -> list[Finding]:
        truncated_diff = _truncate_diff(diff, settings.max_diff_tokens)
        try:
            message = await self._client.messages.create(
                model=settings.claude_model,
                max_tokens=4096,
                system=self.SYSTEM_PROMPT,
                messages=[{"role": "user", "content": truncated_diff}],
            )
            self._total_tokens += message.usage.input_tokens + message.usage.output_tokens
            raw = message.content[0].text if message.content else "[]"
            return _parse_findings(raw, self.agent_type)
        except anthropic.APIError as exc:
            logger.warning(
                "claude_api_error",
                extra={"agent": self.agent_type.value, "error": str(exc)},
            )
            return []
        except Exception as exc:
            logger.warning(
                "agent_unexpected_error",
                extra={"agent": self.agent_type.value, "error": str(exc)},
            )
            return []


def _truncate_diff(diff: str, max_tokens: int) -> str:
    words = diff.split()
    # rough approximation: 1 token ≈ 0.75 words
    max_words = int(max_tokens * 0.75)
    if len(words) <= max_words:
        return diff
    truncated = " ".join(words[:max_words])
    return f"{truncated}\n\n[DIFF TRUNCATED — {max_tokens} tokens exceeded limit]"


def _parse_findings(raw: str, agent_type: AgentType) -> list[Finding]:
    raw = raw.strip()
    # strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1]
        raw = raw.rsplit("```", 1)[0]

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.warning("malformed_json_from_claude", extra={"agent": agent_type.value, "error": str(exc)})
        return []

    if not isinstance(data, list):
        logger.warning("unexpected_response_shape", extra={"agent": agent_type.value})
        return []

    findings: list[Finding] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        item["agent"] = agent_type.value
        try:
            findings.append(Finding.model_validate(item))
        except Exception as exc:
            logger.warning("invalid_finding", extra={"agent": agent_type.value, "error": str(exc)})
    return findings
