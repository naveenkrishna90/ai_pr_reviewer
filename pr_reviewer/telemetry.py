from __future__ import annotations

import logging

from pr_reviewer.models import FindingsReport, Severity, settings

logger = logging.getLogger(__name__)


def emit_review_metrics(report: FindingsReport) -> None:
    counts = {s: 0 for s in Severity}
    for f in report.findings:
        counts[f.severity] += 1

    if settings.applicationinsights_connection_string:
        _emit_to_azure_monitor(report, counts)
    else:
        _emit_to_log(report, counts)


def _emit_to_azure_monitor(report: FindingsReport, counts: dict[Severity, int]) -> None:
    try:
        from azure.monitor.opentelemetry import configure_azure_monitor
        from opentelemetry import metrics

        configure_azure_monitor(connection_string=settings.applicationinsights_connection_string)
        meter = metrics.get_meter("pr_reviewer")

        meter.create_gauge("pr_reviewer.review_duration_ms").set(report.review_duration_ms)
        meter.create_gauge("pr_reviewer.total_tokens_used").set(report.total_tokens_used)
        meter.create_gauge("pr_reviewer.findings_critical").set(counts[Severity.CRITICAL])
        meter.create_gauge("pr_reviewer.findings_high").set(counts[Severity.HIGH])
        meter.create_gauge("pr_reviewer.findings_medium").set(counts[Severity.MEDIUM])
        meter.create_gauge("pr_reviewer.findings_low").set(counts[Severity.LOW])
    except Exception as exc:
        logger.warning("azure_monitor_emit_failed", extra={"error": str(exc)})
        _emit_to_log(report, counts)


def _emit_to_log(report: FindingsReport, counts: dict[Severity, int]) -> None:
    logger.info(
        "review_metrics",
        extra={
            "pr_id": report.pr_id,
            "review_duration_ms": report.review_duration_ms,
            "total_tokens_used": report.total_tokens_used,
            "findings_critical": counts[Severity.CRITICAL],
            "findings_high": counts[Severity.HIGH],
            "findings_medium": counts[Severity.MEDIUM],
            "findings_low": counts[Severity.LOW],
            "verdict": report.verdict.value,
        },
    )
