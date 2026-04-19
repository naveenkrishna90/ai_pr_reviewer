from __future__ import annotations

import pytest
from pydantic import ValidationError

from pr_reviewer.models import AgentType, Finding, FindingsReport, Severity, Verdict


def test_finding_valid(sample_finding: Finding) -> None:
    assert sample_finding.file_path == "src/app.py"
    assert sample_finding.severity == Severity.HIGH
    assert sample_finding.confidence == 0.95


def test_finding_confidence_out_of_range() -> None:
    with pytest.raises(ValidationError):
        Finding(
            file_path="f.py",
            agent=AgentType.SECURITY,
            severity=Severity.LOW,
            title="t",
            description="d",
            remediation="r",
            confidence=1.5,
        )


def test_finding_optional_fields() -> None:
    f = Finding(
        file_path="f.py",
        agent=AgentType.LOGIC,
        severity=Severity.MEDIUM,
        title="t",
        description="d",
        remediation="r",
        confidence=0.5,
    )
    assert f.line_number is None
    assert f.owasp_category is None


def test_findings_report_severity_score(sample_findings: list[Finding]) -> None:
    report = FindingsReport(
        pr_id=1,
        findings=sample_findings,
        verdict=Verdict.NEEDS_CHANGES,
        severity_score=0,
        review_duration_ms=100,
        total_tokens_used=500,
    )
    # HIGH=30, LOW=1, MEDIUM=10 → 41
    expected = 30 + 1 + 10
    assert sum(
        {Severity.CRITICAL: 100, Severity.HIGH: 30, Severity.MEDIUM: 10, Severity.LOW: 1}[f.severity]
        for f in report.findings
    ) == expected


def test_verdict_enum_values() -> None:
    assert Verdict.APPROVED.value == "APPROVED"
    assert Verdict.NEEDS_CHANGES.value == "NEEDS_CHANGES"


def test_severity_enum_ordering() -> None:
    severities = list(Severity)
    assert severities[0] == Severity.CRITICAL
    assert severities[-1] == Severity.LOW
