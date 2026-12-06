"""Acceptance tests against the three synthetic oracle cases (SPEC Section 5)."""

from __future__ import annotations

import re
from pathlib import Path

from engine.analyzer.ingestion import strip_test_oracle
from engine.pipeline import review_synthetic_case
from engine.report import validate_report

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def _extract_numbers(text: str) -> list[str]:
    return sorted(re.findall(r"\b\d[\d,\.]*%?", text))


def test_oracle_section_is_strictly_stripped() -> None:
    for fname in ["01-Madar-Workbench.md", "02-Mirbat-Learning.md", "03-Nasab-Resource.md"]:
        raw = (EXAMPLES_DIR / fname).read_text(encoding="utf-8")
        assert "## TEST-ORACLE" in raw
        cleaned = strip_test_oracle(raw)
        assert "TEST-ORACLE" not in cleaned
        assert "NO_FALSE_POSITIVE" not in cleaned


def test_case_01_madar_workbench() -> None:
    report = review_synthetic_case(
        EXAMPLES_DIR / "01-Madar-Workbench.md",
        grok_mode="mock",
        test_mode=True,
    )
    validate_report(report)

    rule_ids = {f["rule_id"] for f in report["findings"]}
    expected = {
        "ENTITY_STATUS_MISMATCH",
        "PRODUCT_SCOPE_MISMATCH",
        "FORMULA_MISMATCH",
        "VALUATION_MISMATCH",
    }
    assert expected.issubset(rule_ids), f"Missing expected findings: {expected - rule_ids}"
    # No false positives: rounding (1.90M / 0.19M), capital vs funding, FIX-101 in test mode
    assert "ACTIVITY_CODE_MISSING" not in rule_ids
    assert "MISSING_SUPPORT" not in rule_ids
    assert "MISSING_CONDITIONAL_NOC" not in rule_ids
    assert "OWNERSHIP_CONSISTENCY" not in rule_ids

    # Check exact arithmetic evidence
    formula_f = next(f for f in report["findings"] if f["rule_id"] == "FORMULA_MISMATCH")
    assert "56,970" in formula_f["reference_value"]
    assert "51,200" in formula_f["current_value"]

    val_f = next(f for f in report["findings"] if f["rule_id"] == "VALUATION_MISMATCH")
    assert "3,033,000" in val_f["reference_value"]
    assert "3,220,000" in val_f["current_value"]

    assert report["readiness"]["status"] == "needs_completion"
    assert report["readiness"]["critical_pending"] is True

    # Numeric consistency between AR and EN executive summaries
    assert _extract_numbers(report["executive_summary"]["ar"]) == _extract_numbers(
        report["executive_summary"]["en"]
    )


def test_case_01_rejects_synthetic_fix_code_in_production_mode() -> None:
    report = review_synthetic_case(
        EXAMPLES_DIR / "01-Madar-Workbench.md",
        grok_mode="mock",
        test_mode=False,
    )
    rule_ids = {f["rule_id"] for f in report["findings"]}
    assert "ACTIVITY_CODE_MISSING" in rule_ids


def test_case_02_mirbat_learning() -> None:
    report = review_synthetic_case(
        EXAMPLES_DIR / "02-Mirbat-Learning.md",
        grok_mode="mock",
        test_mode=True,
    )
    validate_report(report)

    findings_by_id = {f["rule_id"]: f for f in report["findings"]}
    expected = {
        "MIN_CASH_MISMATCH",
        "UNIT_COST_MISMATCH",
        "TEAM_DETAILS_MISSING",
        "ACTIVITY_CODE_MISSING",
        "MISSING_CONDITIONAL_NOC",
        "MISSING_SUPPORT",
        "INTERNAL_LOI_GAP",
    }
    assert expected.issubset(findings_by_id.keys()), f"Missing: {expected - findings_by_id.keys()}"

    # Scope separation: NOC & Support are official; LOI is internal
    assert findings_by_id["MISSING_CONDITIONAL_NOC"]["scope"] == "official"
    assert findings_by_id["MISSING_SUPPORT"]["scope"] == "official"
    assert findings_by_id["INTERNAL_LOI_GAP"]["scope"] == "internal"

    # Support letter responsibility assigned to incubator
    d08_inv = next(i for i in report["inventory"] if i["doc_id"] == "D08")
    assert d08_inv["responsible_party"] == "incubator"
    assert d08_inv["status"] == "missing"

    # Min cash finding mentions 460,000 quarterly and does not claim monthly minimum
    min_cash = findings_by_id["MIN_CASH_MISMATCH"]
    assert "460,000" in min_cash["reference_value"]
    assert "شهري" in min_cash["explanation_ar"]
    assert "monthly" in min_cash["explanation_en"].lower()

    # Unit cost math: 14,400 * 34 = 489,600 vs 518,000
    uc = findings_by_id["UNIT_COST_MISMATCH"]
    assert "489,600" in uc["reference_value"]
    assert "518,000" in uc["current_value"]

    # No false positive on 2.6M rounding or capital vs funding
    assert "FORMULA_MISMATCH" not in findings_by_id
    assert "OWNERSHIP_CONSISTENCY" not in findings_by_id

    assert _extract_numbers(report["executive_summary"]["ar"]) == _extract_numbers(
        report["executive_summary"]["en"]
    )


def test_case_03_nasab_resource() -> None:
    report = review_synthetic_case(
        EXAMPLES_DIR / "03-Nasab-Resource.md",
        grok_mode="mock",
        test_mode=True,
    )
    validate_report(report)

    assert report["findings"] == [], f"Unexpected findings on consistent case: {report['findings']}"

    # D07 is not_applicable and does not penalize score
    d07_inv = next(i for i in report["inventory"] if i["doc_id"] == "D07")
    assert d07_inv["status"] == "not_applicable"
    assert d07_inv["applicability"] == "not_applicable"

    assert report["readiness"]["score"] == 100.0
    assert report["readiness"]["coverage"] == 100.0
    assert report["readiness"]["status"] == "ready"
    assert _extract_numbers(report["executive_summary"]["ar"]) == _extract_numbers(
        report["executive_summary"]["en"]
    )
