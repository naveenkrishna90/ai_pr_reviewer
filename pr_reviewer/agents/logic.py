from __future__ import annotations

from pr_reviewer.agents.base import BaseAgent
from pr_reviewer.models import AgentType, Finding

SYSTEM_PROMPT = (
    "You are a logic and correctness reviewer. Analyse the provided diff for: unguarded null or undefined "
    "dereferences, missing error handling on async calls, off-by-one errors in loops and array accesses, "
    "unreachable code branches, and incorrect boolean logic. For each finding return: file_path, "
    "line_number, severity (CRITICAL if exploitable, HIGH for likely runtime crash, MEDIUM for possible "
    "incorrect behaviour, LOW for edge case), title, description, remediation (include a corrected code "
    "snippet), and confidence (0-1)."
)


class LogicAgent(BaseAgent):
    agent_type = AgentType.LOGIC
    SYSTEM_PROMPT = SYSTEM_PROMPT

    async def review(self, diff: str) -> list[Finding]:
        return await self._call_claude(diff)
