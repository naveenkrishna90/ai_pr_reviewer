from __future__ import annotations

from unittest.mock import patch

import pytest

from pr_reviewer.models import AgentType, Finding, FindingsReport, Severity, Verdict
from pr_reviewer.telemetry import emit_review_metrics


def _make_report() -> FindingsReport:
    return FindingsReport(
        pr_id=1,
        findings=[
            Finding(
                file_path="f.py",
                agent=AgentType.SECURITY,
                severity=Severity.CRITICAL,
                title="t",
                description="d",
                remediation="r",
                confidence=0.9,
            )
        ],
        verdict=Verdict.NEEDS_CHANGES,
        severity_score=100,
        review_duration_ms=250,
        total_tokens_used=800,
    )


def test_emit_to_log_when_no_connection_string() -> None:
    report = _make_report()
    with patch("pr_reviewer.telemetry.settings") as mock_settings:
        mock_settings.applicationinsights_connection_string = ""
        with patch("pr_reviewer.telemetry._emit_to_log") as mock_log:
            emit_review_metrics(report)
    mock_log.assert_called_once_with(report, {Severity.CRITICAL: 1, Severity.HIGH: 0, Severity.MEDIUM: 0, Severity.LOW: 0})


def test_emit_to_azure_monitor_called_when_connection_string_set() -> None:
    report = _make_report()
    with patch("pr_reviewer.telemetry.settings") as mock_settings:
        mock_settings.applicationinsights_connection_string = "InstrumentationKey=fake"
        with patch("pr_reviewer.telemetry._emit_to_azure_monitor") as mock_az:
            emit_review_metrics(report)
    mock_az.assert_called_once()


def test_emit_to_log_directly() -> None:
    report = _make_report()
    counts = {Severity.CRITICAL: 1, Severity.HIGH: 0, Severity.MEDIUM: 0, Severity.LOW: 0}
    import logging
    with patch.object(logging.getLogger("pr_reviewer.telemetry"), "info") as mock_log:
        from pr_reviewer.telemetry import _emit_to_log
        _emit_to_log(report, counts)
    mock_log.assert_called_once()
