from __future__ import annotations

from pr_reviewer.agents.base import BaseAgent
from pr_reviewer.models import AgentType, Finding

SYSTEM_PROMPT = (
    "You are a code style reviewer. Analyse the provided code diff for: naming convention violations "
    "(camelCase for variables, PascalCase for classes), inconsistent import ordering, missing or malformed "
    "docstrings, excessive line length (> 120 chars), and unused imports. Skip auto-generated files. "
    "Return findings ONLY as a JSON array with fields: file_path, line_number, severity (always LOW), "
    "title, description, remediation, and confidence (0-1)."
)


class StyleAgent(BaseAgent):
    agent_type = AgentType.STYLE
    SYSTEM_PROMPT = SYSTEM_PROMPT

    async def review(self, diff: str) -> list[Finding]:
        return await self._call_claude(diff)
