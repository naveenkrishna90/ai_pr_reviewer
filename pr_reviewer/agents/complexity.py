from __future__ import annotations

from pr_reviewer.agents.base import BaseAgent
from pr_reviewer.models import AgentType, Finding

SYSTEM_PROMPT = (
    "You are a code complexity analyser. For each changed function or method in the diff, estimate "
    "cyclomatic complexity (flag if > 10) and cognitive complexity (flag if > 15). Return findings ONLY "
    "as a JSON array with fields: file_path, line_number, severity (HIGH if cyclomatic > 20, else MEDIUM), "
    "title (include the function name and score), description, and remediation (suggest specific refactor "
    "pattern). Confidence should reflect certainty of your complexity estimate."
)


class ComplexityAgent(BaseAgent):
    agent_type = AgentType.COMPLEXITY
    SYSTEM_PROMPT = SYSTEM_PROMPT

    async def review(self, diff: str) -> list[Finding]:
        return await self._call_claude(diff)
