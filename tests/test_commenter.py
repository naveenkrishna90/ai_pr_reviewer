from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from pr_reviewer.commenter import _build_inline_comment, _build_summary, post_review
from pr_reviewer.models import AgentType, Finding, FindingsReport, Severity, Verdict


def _make_report(findings: list[Finding], verdict: Verdict = Verdict.APPROVED) -> FindingsReport:
    score = sum({Severity.CRITICAL: 100, Severity.HIGH: 30, Severity.MEDIUM: 10, Severity.LOW: 1}[f.severity] for f in findings)
    return FindingsReport(
        pr_id=42,
        findings=findings,
        verdict=verdict,
        severity_score=score,
        review_duration_ms=500,
        total_tokens_used=1000,
    )


def _make_finding(severity: Severity = Severity.HIGH, line_number: int | None = 5) -> Finding:
    return Finding(
        file_path="src/app.py",
        line_number=line_number,
        agent=AgentType.SECURITY,
        severity=severity,
        title="Test finding",
        description="A test finding.",
        remediation="Fix it.",
        confidence=0.9,
    )


def test_build_summary_approved() -> None:
    report = _make_report([_make_finding(Severity.LOW)])
    summary = _build_summary(report)
    assert "APPROVED" in summary
    assert "LOW" in summary


def test_build_summary_needs_changes() -> None:
    report = _make_report([_make_finding(Severity.CRITICAL)], Verdict.NEEDS_CHANGES)
    summary = _build_summary(report)
    assert "NEEDS CHANGES" in summary
    assert "CRITICAL" in summary


def test_build_summary_with_failed_agents() -> None:
    report = _make_report([])
    report.failed_agents.append(AgentType.STYLE)
    summary = _build_summary(report)
    assert "STYLE agent failed" in summary


def test_build_inline_comment() -> None:
    finding = _make_finding()
    comment = _build_inline_comment(finding)
    assert "SECURITY" in comment
    assert "Test finding" in comment
    assert "Fix it." in comment
    assert "90%" in comment


@pytest.mark.asyncio
async def test_post_review_new_thread(sample_findings: list[Finding]) -> None:
    report = _make_report(sample_findings)
    with patch("pr_reviewer.commenter.ADOClient") as mock_cls:
        mock_ado = MagicMock()
        mock_ado.get_existing_summary_thread = AsyncMock(return_value=None)
        mock_ado.post_summary_comment = AsyncMock(return_value=1)
        mock_ado.post_inline_comment = AsyncMock(return_value=2)
        mock_ado.set_vote = AsyncMock()
        mock_cls.return_value = mock_ado

        await post_review(report, "repo-id")

    mock_ado.post_summary_comment.assert_called_once()
    mock_ado.update_summary_comment.assert_not_called()


@pytest.mark.asyncio
async def test_post_review_updates_existing_thread(sample_findings: list[Finding]) -> None:
    report = _make_report(sample_findings)
    with patch("pr_reviewer.commenter.ADOClient") as mock_cls:
        mock_ado = MagicMock()
        mock_ado.get_existing_summary_thread = AsyncMock(return_value=7)
        mock_ado.update_summary_comment = AsyncMock()
        mock_ado.post_inline_comment = AsyncMock(return_value=2)
        mock_ado.set_vote = AsyncMock()
        mock_cls.return_value = mock_ado

        await post_review(report, "repo-id")

    mock_ado.update_summary_comment.assert_called_once()
    mock_ado.post_summary_comment.assert_not_called()


@pytest.mark.asyncio
async def test_post_review_sets_vote_approved() -> None:
    report = _make_report([], Verdict.APPROVED)
    with patch("pr_reviewer.commenter.ADOClient") as mock_cls:
        mock_ado = MagicMock()
        mock_ado.get_existing_summary_thread = AsyncMock(return_value=None)
        mock_ado.post_summary_comment = AsyncMock(return_value=1)
        mock_ado.post_inline_comment = AsyncMock(return_value=2)
        mock_ado.set_vote = AsyncMock()
        mock_cls.return_value = mock_ado

        await post_review(report, "repo-id")

    mock_ado.set_vote.assert_called_once_with(42, "repo-id", 10)


@pytest.mark.asyncio
async def test_post_review_sets_vote_rejected() -> None:
    report = _make_report([_make_finding(Severity.CRITICAL)], Verdict.NEEDS_CHANGES)
    with patch("pr_reviewer.commenter.ADOClient") as mock_cls:
        mock_ado = MagicMock()
        mock_ado.get_existing_summary_thread = AsyncMock(return_value=None)
        mock_ado.post_summary_comment = AsyncMock(return_value=1)
        mock_ado.post_inline_comment = AsyncMock(return_value=2)
        mock_ado.set_vote = AsyncMock()
        mock_cls.return_value = mock_ado

        await post_review(report, "repo-id")

    mock_ado.set_vote.assert_called_once_with(42, "repo-id", -10)


@pytest.mark.asyncio
async def test_post_review_inline_comment_failure_does_not_abort() -> None:
    finding = _make_finding(line_number=10)
    report = _make_report([finding])
    with patch("pr_reviewer.commenter.ADOClient") as mock_cls:
        mock_ado = MagicMock()
        mock_ado.get_existing_summary_thread = AsyncMock(return_value=None)
        mock_ado.post_summary_comment = AsyncMock(return_value=1)
        mock_ado.post_inline_comment = AsyncMock(side_effect=RuntimeError("network error"))
        mock_ado.set_vote = AsyncMock()
        mock_cls.return_value = mock_ado

        await post_review(report, "repo-id")

    mock_ado.set_vote.assert_called_once()
