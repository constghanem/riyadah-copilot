"""Structured report builder and bilingual Markdown renderer."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from engine.analyzer.grok_client import GrokSummaryResult
from engine.analyzer.models import CaseMetadata, DocumentRecord, Finding, ReadinessResult
from engine.checklist import RulesetBundle

from .schema import validate_report


def build_report_dict(
    metadata: CaseMetadata,
    docs: list[DocumentRecord],
    findings: list[Finding],
    readiness: ReadinessResult,
    grok_result: GrokSummaryResult,
    ruleset: RulesetBundle,
) -> dict[str, Any]:
    """Assemble and schema-validate the complete review report payload."""
    report: dict[str, Any] = {
        "review_id": f"REV-{metadata.case_id}-{uuid.uuid4().hex[:8].upper()}",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ruleset_version": ruleset.ruleset_version,
        "synthetic": metadata.synthetic,
        "metadata": {
            "case_id": metadata.case_id,
            "project_name_ar": metadata.project_name_ar,
            "project_name_en": metadata.project_name_en,
            "applicant_profile": metadata.applicant_profile,
            "review_track": metadata.review_track,
            "financial_reference_doc_id": metadata.financial_reference_doc_id,
            "case_date": metadata.case_date,
        },
        "official_sources": ruleset.official_sources,
        "grok_status": grok_result.status,
        "grok_model": grok_result.model,
        "grok_error": grok_result.error,
        "inventory": [
            {
                "doc_id": d.doc_id,
                "doc_type": d.doc_type,
                "title": d.title,
                "filename": d.filename,
                "file_format": d.file_format,
                "language": d.language,
                "status": d.status,
                "applicability": d.applicability,
                "responsible_party": d.responsible_party,
                "content_hash": d.content_hash,
                "duplicate_of": d.duplicate_of,
                "notes": d.notes,
            }
            for d in docs
        ],
        "findings": [
            {
                "rule_id": f.rule_id,
                "severity": f.severity,
                "scope": f.scope,
                "axis": f.axis,
                "title_ar": f.title_ar,
                "title_en": f.title_en,
                "locator": f.locator,
                "current_value": f.current_value,
                "reference_value": f.reference_value,
                "explanation_ar": f.explanation_ar,
                "explanation_en": f.explanation_en,
                "remediation_ar": f.remediation_ar,
                "remediation_en": f.remediation_en,
                "evidence_refs": f.evidence_refs,
                "needs_user_resolution": f.needs_user_resolution,
            }
            for f in findings
        ],
        "readiness": {
            "score": readiness.score,
            "coverage": readiness.coverage,
            "status": readiness.status,
            "status_ar": readiness.status_ar,
            "status_en": readiness.status_en,
            "earned_points": readiness.earned_points,
            "evaluable_points": readiness.evaluable_points,
            "applicable_points": readiness.applicable_points,
            "critical_pending": readiness.critical_pending,
            "official_unresolved": readiness.official_unresolved,
            "axis_breakdown": readiness.axis_breakdown,
        },
        "executive_summary": {
            "ar": grok_result.executive_summary_ar,
            "en": grok_result.executive_summary_en,
        },
        "commercial_notes": grok_result.commercial_notes,
    }
    validate_report(report)
    return report


def render_markdown_report(report: dict[str, Any], lang: str = "ar") -> str:
    """Render a downloadable Arabic or English Markdown review report."""
    meta = report["metadata"]
    rd = report["readiness"]
    score_str = f"{rd['score']:.1f} / 100" if rd["score"] is not None else ("درجة غير متاحة" if lang == "ar" else "Unavailable")

    lines: list[str] = []
    if lang == "ar":
        lines.append(f"# تقرير مراجعة حزمة التسجيل للمنشآت الريادية — {meta.get('project_name_ar') or meta['case_id']}")
        lines.append("")
        if report.get("synthetic"):
            lines.append("> **تنبيه:** هذه الحالة تحتوي على بيانات وهمية مخصصة للاختبار والعرض فقط.")
            lines.append("")
        lines.append(f"- **معرّف المراجعة:** `{report['review_id']}`")
        lines.append(f"- **إصدار القواعد:** `{report['ruleset_version']}`")
        lines.append(f"- **درجة الجاهزية التحضيرية الداخلية:** **{score_str}** *(تقييم تحضيري؛ قرار التسجيل من اختصاص وزارة الاستثمار)*")
        lines.append(f"- **تغطية الفحص:** **{rd['coverage']:.1f}%**")
        lines.append(f"- **الحالة:** **{rd['status_ar']}**")
        lines.append(f"- **حالة محرك Grok:** `{report['grok_status']}` (`{report['grok_model']}`)")
        lines.append("")
        lines.append("## الملخص التنفيذي")
        lines.append(report["executive_summary"]["ar"])
        lines.append("")
        lines.append("## جرد المستندات")
        lines.append("| الرمز | المستند | الحالة | الانطباق | الجهة المسؤولة |")
        lines.append("|---|---|---|---|---|")
        for item in report["inventory"]:
            lines.append(
                f"| {item['doc_id']} | {item['title']} | `{item['status']}` | `{item['applicability']}` | `{item['responsible_party']}` |"
            )
        lines.append("")
        lines.append("## الملاحظات والإصلاحات المرتبة")
        if not report["findings"]:
            lines.append("لا توجد ملاحظات أو تعارضات مرصودة ضمن القواعد المطبّقة.")
        for idx, f in enumerate(report["findings"], start=1):
            lines.append(f"### {idx}. [{f['severity'].upper()} | {f['scope']}] {f['title_ar']} (`{f['rule_id']}`)")
            lines.append(f"- **الموضع:** {f['locator']}")
            lines.append(f"- **القيمة الحالية:** {f['current_value']}")
            if f.get("reference_value"):
                lines.append(f"- **القيمة المرجعية:** {f['reference_value']}")
            lines.append(f"- **الشرح:** {f['explanation_ar']}")
            lines.append(f"- **خطوة الإصلاح:** {f['remediation_ar']}")
            lines.append("")
    else:
        lines.append(f"# Entrepreneurial Registration Pre-Submission Report — {meta.get('project_name_en') or meta['case_id']}")
        lines.append("")
        if report.get("synthetic"):
            lines.append("> **Notice:** This case uses synthetic fixture data for testing and demonstration only.")
            lines.append("")
        lines.append(f"- **Review ID:** `{report['review_id']}`")
        lines.append(f"- **Ruleset Version:** `{report['ruleset_version']}`")
        lines.append(f"- **Preparatory Readiness Score:** **{score_str}** *(internal preparatory score; registration decisions belong solely to MISA)*")
        lines.append(f"- **Audit Coverage:** **{rd['coverage']:.1f}%**")
        lines.append(f"- **Status:** **{rd['status_en']}**")
        lines.append(f"- **Grok Engine Status:** `{report['grok_status']}` (`{report['grok_model']}`)")
        lines.append("")
        lines.append("## Executive Summary")
        lines.append(report["executive_summary"]["en"])
        lines.append("")
        lines.append("## Document Inventory")
        lines.append("| ID | Document | Status | Applicability | Responsible Party |")
        lines.append("|---|---|---|---|---|")
        for item in report["inventory"]:
            lines.append(
                f"| {item['doc_id']} | {item['title']} | `{item['status']}` | `{item['applicability']}` | `{item['responsible_party']}` |"
            )
        lines.append("")
        lines.append("## Prioritized Findings & Remediations")
        if not report["findings"]:
            lines.append("No conflicts or compliance gaps detected under the active ruleset.")
        for idx, f in enumerate(report["findings"], start=1):
            lines.append(f"### {idx}. [{f['severity'].upper()} | {f['scope']}] {f['title_en']} (`{f['rule_id']}`)")
            lines.append(f"- **Locator:** {f['locator']}")
            lines.append(f"- **Current Value:** {f['current_value']}")
            if f.get("reference_value"):
                lines.append(f"- **Reference Value:** {f['reference_value']}")
            lines.append(f"- **Explanation:** {f['explanation_en']}")
            lines.append(f"- **Remediation:** {f['remediation_en']}")
            lines.append("")

    return "\n".join(lines)
