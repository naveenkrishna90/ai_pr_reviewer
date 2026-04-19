from __future__ import annotations

import asyncio
import logging
import time

from pr_reviewer.ado_client import ADOClient
from pr_reviewer.agents.complexity import ComplexityAgent
from pr_reviewer.agents.logic import LogicAgent
from pr_reviewer.agents.security import SecurityAgent
from pr_reviewer.agents.style import StyleAgent
from pr_reviewer.models import AgentType, Finding, FindingsReport, Severity, Verdict

logger = logging.getLogger(__name__)

_SEVERITY_WEIGHTS = {
    Severity.CRITICAL: 100,
    Severity.HIGH: 30,
    Severity.MEDIUM: 10,
    Severity.LOW: 1,
}


async def run_review(pr_id: int, repo_id: str) -> FindingsReport:
    start_ms = int(time.monotonic() * 1000)

    ado = ADOClient()
    diff = await ado.get_pr_diff(pr_id, repo_id)

    agents = [SecurityAgent(), StyleAgent(), ComplexityAgent(), LogicAgent()]
    agent_types = [AgentType.SECURITY, AgentType.STYLE, AgentType.COMPLEXITY, AgentType.LOGIC]

    results = await asyncio.gather(*[a.review(diff) for a in agents], return_exceptions=True)

    all_findings: list[Finding] = []
    failed_agents: list[AgentType] = []
    total_tokens = 0

    for agent, agent_type, result in zip(agents, agent_types, results):
        if isinstance(result, BaseException):
            logger.warning("agent_failed", extra={"agent": agent_type.value, "error": str(result)})
            failed_agents.append(agent_type)
        else:
            all_findings.extend(result)
            total_tokens += agent.total_tokens

    severity_score = _compute_score(all_findings)
    verdict = _compute_verdict(all_findings, severity_score)
    duration_ms = int(time.monotonic() * 1000) - start_ms

    logger.info(
        "review_complete",
        extra={
            "pr_id": pr_id,
            "findings": len(all_findings),
            "verdict": verdict.value,
            "duration_ms": duration_ms,
            "tokens": total_tokens,
        },
    )

    return FindingsReport(
        pr_id=pr_id,
        findings=all_findings,
        verdict=verdict,
        severity_score=severity_score,
        review_duration_ms=duration_ms,
        total_tokens_used=total_tokens,
        failed_agents=failed_agents,
    )


def _compute_score(findings: list[Finding]) -> int:
    return sum(_SEVERITY_WEIGHTS[f.severity] for f in findings)


def _compute_verdict(findings: list[Finding], score: int) -> Verdict:
    has_critical = any(f.severity == Severity.CRITICAL for f in findings)
    if has_critical or score > 200:
        return Verdict.NEEDS_CHANGES
    return Verdict.APPROVED
