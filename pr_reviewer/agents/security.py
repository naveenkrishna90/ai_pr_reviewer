from __future__ import annotations

from pr_reviewer.agents.base import BaseAgent
from pr_reviewer.models import AgentType, Finding

SYSTEM_PROMPT = (
    "You are a security code reviewer. Analyse the provided code diff for: OWASP Top 10 vulnerabilities, "
    "hardcoded secrets and API keys, SQL and command injection patterns, insecure cryptographic usage, "
    "and missing input validation. Return findings ONLY as a JSON array. For each finding include: "
    "file_path, line_number, severity (CRITICAL/HIGH/MEDIUM/LOW), title, description, remediation, "
    "owasp_category, and confidence (0-1). If no issues are found, return an empty array. "
    "Do not include explanatory prose outside the JSON."
)


class SecurityAgent(BaseAgent):
    agent_type = AgentType.SECURITY
    SYSTEM_PROMPT = SYSTEM_PROMPT

    async def review(self, diff: str) -> list[Finding]:
        return await self._call_claude(diff)
