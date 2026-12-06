"""Core data models for Riyadah Copilot review pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


@dataclass
class CaseMetadata:
    case_id: str = "CASE-001"
    project_name_ar: str = ""
    project_name_en: str = ""
    applicant_profile: str = "undetermined"
    # "individual_resident_in_ksa" | "individual_nonresident_in_ksa" | "corporate_entity" | "undetermined"
    review_track: str = "new_registration"
    # "new_registration" | "amendment" | "renewal" | "undetermined"
    exemption_status: str = "undetermined"
    financial_reference_doc_id: str | None = "D04"
    synthetic: bool = False
    case_date: str | None = None


@dataclass
class TableData:
    doc_id: str
    locator: str
    headers: list[str]
    rows: list[list[str]]


@dataclass
class DocumentRecord:
    doc_id: str
    doc_type: str
    # business_plan, feasibility_study, pitch_deck, financial_analysis,
    # startup_brief, letter_of_intent, no_objection_letter, support_letter, supporting_doc
    title: str
    filename: str
    file_format: str
    language: str = "ar"
    version: str = "1.0"
    content_hash: str = ""
    status: str = "present"
    # present | missing | unreadable | not_applicable | undetermined | unsupported
    applicability: str = "applicable"
    # applicable | not_applicable | undetermined
    responsible_party: str = "founder"
    # founder | incubator | employer | undetermined
    raw_text: str = ""
    tables: list[TableData] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    duplicate_of: str | None = None


@dataclass
class EvidenceItem:
    field: str
    doc_id: str
    locator: str
    raw_value: str
    normalized_value: Any
    period: str | None = None
    unit: str | None = None
    status: str = "extracted"
    # extracted | missing | ambiguous | unverifiable


@dataclass
class Finding:
    rule_id: str
    severity: str  # critical | important | improvement
    scope: str  # official | internal
    axis: str
    title_ar: str
    title_en: str
    locator: str
    current_value: str
    reference_value: str | None
    explanation_ar: str
    explanation_en: str
    remediation_ar: str
    remediation_en: str
    evidence_refs: list[dict[str, Any]] = field(default_factory=list)
    needs_user_resolution: bool = False


@dataclass
class RuleEvaluation:
    rule_id: str
    axis: str
    weight: int
    scope: str
    status: str  # passed | partial | failed | not_applicable | unverifiable
    score_ratio: Decimal = Decimal("0")
    note: str = ""


@dataclass
class ReadinessResult:
    score: float | None
    coverage: float
    status: str  # ready | needs_completion | unavailable
    status_ar: str
    status_en: str
    earned_points: float
    evaluable_points: float
    applicable_points: float
    critical_pending: bool
    official_unresolved: bool
    axis_breakdown: dict[str, dict[str, Any]] = field(default_factory=dict)
