from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from pr_reviewer.models import AgentType, Finding, FindingsReport, Severity, Verdict
from pr_reviewer.orchestrator import _compute_score, _compute_verdict, run_review


def _make_finding(severity: Severity, agent: AgentType = AgentType.SECURITY) -> Finding:
    return Finding(
        file_path="f.py",
        agent=agent,
        severity=severity,
        title="t",
        description="d",
        remediation="r",
        confidence=0.8,
    )


def test_compute_score_empty() -> None:
    assert _compute_score([]) == 0


def test_compute_score_mixed() -> None:
    findings = [
        _make_finding(Severity.CRITICAL),
        _make_finding(Severity.HIGH),
        _make_finding(Severity.MEDIUM),
        _make_finding(Severity.LOW),
    ]
    assert _compute_score(findings) == 100 + 30 + 10 + 1


def test_compute_verdict_approved() -> None:
    findings = [_make_finding(Severity.MEDIUM)]
    assert _compute_verdict(findings, 10) == Verdict.APPROVED


def test_compute_verdict_critical_triggers_needs_changes() -> None:
    findings = [_make_finding(Severity.CRITICAL)]
    assert _compute_verdict(findings, 100) == Verdict.NEEDS_CHANGES


def test_compute_verdict_high_score_triggers_needs_changes() -> None:
    # score > 200 but no CRITICAL
    findings = [_make_finding(Severity.HIGH)] * 8  # 8 * 30 = 240
    assert _compute_verdict(findings, 240) == Verdict.NEEDS_CHANGES


@pytest.mark.asyncio
async def test_run_review_parallel_execution(sample_findings: list[Finding]) -> None:
    with (
        patch("pr_reviewer.orchestrator.ADOClient") as mock_ado_cls,
        patch("pr_reviewer.orchestrator.SecurityAgent") as mock_sec,
        patch("pr_reviewer.orchestrator.StyleAgent") as mock_style,
        patch("pr_reviewer.orchestrator.ComplexityAgent") as mock_comp,
        patch("pr_reviewer.orchestrator.LogicAgent") as mock_logic,
    ):
        mock_ado = MagicMock()
        mock_ado.get_pr_diff = AsyncMock(return_value="diff content")
        mock_ado_cls.return_value = mock_ado

        for mock_cls in [mock_sec, mock_style, mock_comp, mock_logic]:
            inst = MagicMock()
            inst.review = AsyncMock(return_value=[sample_findings[0]])
            inst.total_tokens = 100
            mock_cls.return_value = inst

        report = await run_review(pr_id=42, repo_id="repo-abc")

    assert isinstance(report, FindingsReport)
    assert report.pr_id == 42
    assert len(report.findings) == 4  # one from each agent
    assert report.failed_agents == []


@pytest.mark.asyncio
async def test_run_review_partial_failure(sample_findings: list[Finding]) -> None:
    with (
        patch("pr_reviewer.orchestrator.ADOClient") as mock_ado_cls,
        patch("pr_reviewer.orchestrator.SecurityAgent") as mock_sec,
        patch("pr_reviewer.orchestrator.StyleAgent") as mock_style,
        patch("pr_reviewer.orchestrator.ComplexityAgent") as mock_comp,
        patch("pr_reviewer.orchestrator.LogicAgent") as mock_logic,
    ):
        mock_ado = MagicMock()
        mock_ado.get_pr_diff = AsyncMock(return_value="diff")
        mock_ado_cls.return_value = mock_ado

        good = MagicMock()
        good.review = AsyncMock(return_value=[sample_findings[0]])
        good.total_tokens = 50

        failing = MagicMock()
        failing.review = AsyncMock(side_effect=RuntimeError("timeout"))
        failing.total_tokens = 0

        mock_sec.return_value = good
        mock_style.return_value = failing
        mock_comp.return_value = good
        mock_logic.return_value = good

        report = await run_review(pr_id=1, repo_id="repo")

    assert len(report.findings) == 3
    assert AgentType.STYLE in report.failed_agents
