from __future__ import annotations

import logging

from pr_reviewer.ado_client import ADOClient
from pr_reviewer.models import AgentType, Finding, FindingsReport, Severity, Verdict

logger = logging.getLogger(__name__)

_SEVERITY_EMOJI = {
    Severity.CRITICAL: "🔴",
    Severity.HIGH: "🟠",
    Severity.MEDIUM: "🟡",
    Severity.LOW: "🔵",
}

_VERDICT_BADGE = {
    Verdict.APPROVED: "✅ **APPROVED**",
    Verdict.NEEDS_CHANGES: "❌ **NEEDS CHANGES**",
}


async def post_review(report: FindingsReport, repo_id: str) -> None:
    ado = ADOClient()
    summary_body = _build_summary(report)

    existing_thread_id = await ado.get_existing_summary_thread(report.pr_id, repo_id)
    if existing_thread_id is not None:
        await ado.update_summary_comment(report.pr_id, repo_id, existing_thread_id, summary_body)
        logger.info("summary_comment_updated", extra={"pr_id": report.pr_id, "thread_id": existing_thread_id})
    else:
        thread_id = await ado.post_summary_comment(report.pr_id, repo_id, summary_body)
        logger.info("summary_comment_posted", extra={"pr_id": report.pr_id, "thread_id": thread_id})

    for finding in report.findings:
        if finding.line_number is not None:
            body = _build_inline_comment(finding)
            try:
                await ado.post_inline_comment(report.pr_id, repo_id, finding.file_path, finding.line_number, body)
            except Exception as exc:
                logger.warning(
                    "inline_comment_failed",
                    extra={"file": finding.file_path, "line": finding.line_number, "error": str(exc)},
                )

    vote = 10 if report.verdict == Verdict.APPROVED else -10
    try:
        await ado.set_vote(report.pr_id, repo_id, vote)
    except Exception as exc:
        logger.warning("vote_failed", extra={"pr_id": report.pr_id, "error": str(exc)})


def _build_summary(report: FindingsReport) -> str:
    counts = {s: 0 for s in Severity}
    for f in report.findings:
        counts[f.severity] += 1

    agent_counts: dict[AgentType, int] = {a: 0 for a in AgentType}
    for f in report.findings:
        agent_counts[f.agent] += 1

    lines = [
        f"## PR Review — {_VERDICT_BADGE[report.verdict]}",
        "",
        f"**Severity score:** {report.severity_score}  |  "
        f"**Duration:** {report.review_duration_ms}ms  |  "
        f"**Tokens used:** {report.total_tokens_used}",
        "",
        "### Findings by severity",
        f"| Severity | Count |",
        f"|---|---|",
    ]
    for severity in Severity:
        lines.append(f"| {_SEVERITY_EMOJI[severity]} {severity.value} | {counts[severity]} |")

    lines += [
        "",
        "### Findings by agent",
        "| Agent | Count |",
        "|---|---|",
    ]
    for agent in AgentType:
        lines.append(f"| {agent.value} | {agent_counts[agent]} |")

    if report.failed_agents:
        lines += ["", "### Warnings"]
        for agent in report.failed_agents:
            lines.append(f"⚠️ {agent.value} agent failed — manual review recommended.")

    return "\n".join(lines)


def _build_inline_comment(finding: Finding) -> str:
    emoji = _SEVERITY_EMOJI[finding.severity]
    return (
        f"{emoji} **[{finding.agent.value}] {finding.title}**\n\n"
        f"{finding.description}\n\n"
        f"**Remediation:** {finding.remediation}\n\n"
        f"*Confidence: {finding.confidence:.0%}*"
    )
