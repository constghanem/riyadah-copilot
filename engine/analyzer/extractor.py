"""Deterministic evidence extractor for Arabic & English startup review packages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .models import DocumentRecord, EvidenceItem, TableData
from .normalization import (
    extract_arabic_count,
    normalize_digits,
    parse_decimal,
    parse_scaled_amount,
)


@dataclass
class ExtractedFacts:
    evidence: list[EvidenceItem] = field(default_factory=list)
    entity_statuses: list[tuple[str, str, str]] = field(default_factory=list)
    # (doc_id, locator, "under_formation" | "registered")
    ownership_splits: list[tuple[str, str, tuple[Decimal, ...]]] = field(default_factory=list)
    product_scopes: list[tuple[str, str, int, int, str]] = field(default_factory=list)
    # (doc_id, locator, modules_count, tracks_count, raw_phrase)
    activity_codes: list[tuple[str, str, str | None]] = field(default_factory=list)
    # (doc_id, locator, code or None if blank placeholder)
    activity_descriptions: list[tuple[str, str, str]] = field(default_factory=list)
    capital_amounts: list[tuple[str, str, Decimal]] = field(default_factory=list)
    funding_amounts: list[tuple[str, str, Decimal]] = field(default_factory=list)
    financial_tables: dict[str, dict[str, dict[str, Decimal]]] = field(default_factory=dict)
    # doc_id -> {row_label: {period_label: Decimal}}
    percent_fee_rules: list[tuple[str, str, str, Decimal]] = field(default_factory=list)
    # (doc_id, locator, fee_keyword, rate_percent)
    valuation_claims: list[tuple[str, str, Decimal, Decimal, str]] = field(default_factory=list)
    # (doc_id, locator, net_profit_multiplier, stated_valuation, formula_text)
    cash_table_entries: list[tuple[str, str, str, Decimal]] = field(default_factory=list)
    # (doc_id, locator, period_label, cash_value)
    min_cash_claims: list[tuple[str, str, Decimal]] = field(default_factory=list)
    unit_cost_rules: list[tuple[str, str, Decimal, str]] = field(default_factory=list)
    # (doc_id, locator, cost_per_unit, unit_label)
    unit_volume_and_cost: list[tuple[str, str, Decimal, Decimal]] = field(default_factory=list)
    # (doc_id, locator, volume, stated_total_cost)
    pitch_rounded_revenues: list[tuple[str, str, str, str]] = field(default_factory=list)
    # (doc_id, locator, period_hint, raw_display)
    pitch_rounded_net_profits: list[tuple[str, str, str, str]] = field(default_factory=list)
    team_placeholders: list[tuple[str, str, str]] = field(default_factory=list)
    named_founders_present: bool = False
    has_problem_and_innovation: bool = False
    has_market_and_revenue_model: bool = False
    has_execution_timeline: bool = False


def _add_evidence(
    facts: ExtractedFacts,
    field_name: str,
    doc_id: str,
    locator: str,
    raw_value: str,
    normalized_value: Any,
    period: str | None = None,
    unit: str | None = None,
    status: str = "extracted",
) -> None:
    facts.evidence.append(
        EvidenceItem(
            field=field_name,
            doc_id=doc_id,
            locator=locator,
            raw_value=raw_value,
            normalized_value=normalized_value,
            period=period,
            unit=unit,
            status=status,
        )
    )


def _extract_slides_or_paragraphs(doc: DocumentRecord) -> list[tuple[str, str]]:
    """Split a document into (locator, text) chunks."""
    chunks: list[tuple[str, str]] = []
    if doc.doc_type == "pitch_deck":
        for line in doc.raw_text.splitlines():
            s = line.strip()
            if not s:
                continue
            m = re.match(r"^-?\s*(?:الشريحة|Slide)\s*(\d+)\s*[—\-–:]\s*(.+)$", normalize_digits(s), re.IGNORECASE)
            if m:
                chunks.append((f"{doc.doc_id}:slide-{m.group(1)}", m.group(2).strip()))
            else:
                chunks.append((f"{doc.doc_id}:text", s))
    else:
        for idx, para in enumerate(re.split(r"\n\s*\n", doc.raw_text), start=1):
            p = para.strip()
            if p and not p.startswith("|"):
                chunks.append((f"{doc.doc_id}:p{idx}", p))
    return chunks


def _parse_financial_table(doc_id: str, table: TableData, facts: ExtractedFacts) -> None:
    headers = [normalize_digits(h) for h in table.headers]
    # Detect quarterly/periodic cash table (2 columns: الفترة | النقد آخر الفترة)
    if len(headers) >= 2 and any("النقد" in h or "cash" in h.lower() for h in headers):
        for row in table.rows:
            if len(row) >= 2:
                val = parse_decimal(row[1])
                if val is not None:
                    period = row[0].strip()
                    facts.cash_table_entries.append((doc_id, table.locator, period, val))
                    _add_evidence(
                        facts,
                        "periodic_cash_balance",
                        doc_id,
                        table.locator,
                        row[1],
                        str(val),
                        period=period,
                        unit="SAR",
                    )
        return

    # Detect 2-column key-value financial table (e.g., D02 Year 2 metrics or single-year table)
    if len(headers) == 2 and any("السنة" in h or "البند" in h or "القيمة" in h for h in headers):
        period_hint = headers[1] if "السنة" in headers[1] else headers[0]
        kv: dict[str, Decimal] = {}
        for row in table.rows:
            if len(row) >= 2:
                val = parse_decimal(row[1])
                if val is not None:
                    label = row[0].strip()
                    kv[label] = val
                    facts.financial_tables.setdefault(doc_id, {}).setdefault(label, {})[period_hint] = val
                    _add_evidence(
                        facts,
                        f"metric:{label}",
                        doc_id,
                        table.locator,
                        row[1],
                        str(val),
                        period=period_hint,
                    )
        # Check for subscriber-month volume + support cost pair
        vol = None
        cost = None
        for k, v in kv.items():
            if "مشترك" in k or "subscriber" in k.lower():
                vol = v
            if "تكلفة دعم" in k or "support cost" in k.lower():
                cost = v
        if vol is not None and cost is not None:
            facts.unit_volume_and_cost.append((doc_id, table.locator, vol, cost))
        return

    # Standard multi-year financial table (البند | السنة 1 | السنة 2 | السنة 3)
    if len(headers) >= 3:
        periods = headers[1:]
        for row in table.rows:
            if len(row) < 2:
                continue
            label = row[0].strip()
            for col_idx, period in enumerate(periods, start=1):
                if col_idx < len(row):
                    val = parse_decimal(row[col_idx])
                    if val is not None:
                        facts.financial_tables.setdefault(doc_id, {}).setdefault(label, {})[period] = val
                        _add_evidence(
                            facts,
                            f"financial_row:{label}",
                            doc_id,
                            f"{table.locator}:{period}",
                            row[col_idx],
                            str(val),
                            period=period,
                            unit="SAR",
                        )


def extract_facts(docs: list[DocumentRecord]) -> ExtractedFacts:
    """Extract normalized facts and evidence references from all present documents."""
    facts = ExtractedFacts()

    for doc in docs:
        if doc.status != "present":
            continue

        # 1. Tables
        for table in doc.tables:
            _parse_financial_table(doc.doc_id, table, facts)

        # 2. Text chunks
        for locator, raw_chunk in _extract_slides_or_paragraphs(doc):
            norm = normalize_digits(raw_chunk)

            # Entity status
            if re.search(r"(مزمع تأسيسها|مزمع تأسيسه|قيد التأسيس|الاسم المحجوز|نيتهما تأسيس|نعتزم تأسيس|under formation)", norm):
                facts.entity_statuses.append((doc.doc_id, locator, "under_formation"))
                _add_evidence(facts, "entity_status", doc.doc_id, locator, raw_chunk[:120], "under_formation")
            elif re.search(r"(شركة مسجلة|مسجلة في السعودية|registered company)", norm):
                facts.entity_statuses.append((doc.doc_id, locator, "registered"))
                _add_evidence(facts, "entity_status", doc.doc_id, locator, raw_chunk[:120], "registered")

            # Ownership percentages (e.g., 55% and 45%, 65% and 35%, 70% and 30%)
            if re.search(r"(الملكية|الشريكان|الأسهم|الحصص|يملك|تملك|المؤسس)", norm):
                pcts = [Decimal(p) for p in re.findall(r"(\d+(?:\.\d+)?)\s*%", norm)]
                if len(pcts) >= 2 and sum(pcts) == Decimal("100"):
                    split = tuple(sorted(pcts, reverse=True))
                    facts.ownership_splits.append((doc.doc_id, locator, split))
                    _add_evidence(
                        facts,
                        "ownership_split",
                        doc.doc_id,
                        locator,
                        "/".join(f"{p}%" for p in split),
                        [str(p) for p in split],
                        unit="percent",
                    )

            # Product launch scope: modules + tracks
            scope_match = re.search(
                r"(\d+)\s*وحدة[^.\n]*?(مسارين|مساران|(?:ثلاثة|ثلاث|أربعة|أربع|خمسة|خمس|\d+)\s*مسارات)",
                norm,
            )
            if scope_match:
                modules = int(scope_match.group(1))
                tracks = extract_arabic_count(scope_match.group(2)) or 0
                if tracks > 0:
                    facts.product_scopes.append((doc.doc_id, locator, modules, tracks, scope_match.group(0)))
                    _add_evidence(
                        facts,
                        "product_scope",
                        doc.doc_id,
                        locator,
                        scope_match.group(0),
                        {"modules": modules, "tracks": tracks},
                    )

            # Activity code (explicit code or blank placeholder)
            code_match = re.search(r"\b(FIX-\d+|ISIC[-\s]?\d{4,6})\b", norm)
            if code_match:
                facts.activity_codes.append((doc.doc_id, locator, code_match.group(1)))
                _add_evidence(facts, "activity_code", doc.doc_id, locator, code_match.group(1), code_match.group(1))
            elif re.search(r"(رقم النشاط|كود النشاط)\s*:?\s*\[(يحدد لاحقًا|فارغ|غير محدد)\]", norm):
                facts.activity_codes.append((doc.doc_id, locator, None))
                _add_evidence(
                    facts,
                    "activity_code",
                    doc.doc_id,
                    locator,
                    "[missing]",
                    None,
                    status="missing",
                )

            if re.search(r"(النشاط المقترح|النشاط التدريبي|النشاط\s*:)", norm):
                facts.activity_descriptions.append((doc.doc_id, locator, raw_chunk[:160]))

            # Capital vs Funding (kept strictly separate per SPEC Section 3.4)
            cap_match = re.search(r"رأس المال(?:\s+المقترح)?\s*([\d,\.]+(?:\s*مليون)?)", norm)
            if cap_match:
                val, _, _ = parse_scaled_amount(cap_match.group(1))
                if val is not None:
                    facts.capital_amounts.append((doc.doc_id, locator, val))
                    _add_evidence(facts, "capital", doc.doc_id, locator, cap_match.group(0), str(val), unit="SAR")

            fund_match = re.search(
                r"(?:التمويل(?:\s+(?:المستهدف|التشغيلي|المطلوب|للتشغيل))?|جولة(?:\s+منفصلة)?)\s*(?:المطلوب\s*)?([\d,\.]+(?:\s*مليون)?)",
                norm,
            )
            if fund_match:
                val, _, _ = parse_scaled_amount(fund_match.group(1))
                if val is not None:
                    facts.funding_amounts.append((doc.doc_id, locator, val))
                    _add_evidence(facts, "funding", doc.doc_id, locator, fund_match.group(0), str(val), unit="SAR")

            # Percentage fee rule (e.g., رسوم الضمان والدفع 3% من إجمالي الإيراد / رسوم التحصيل 2% من الإيرادات)
            fee_match = re.search(
                r"(رسوم\s+(?:الضمان والدفع|التحصيل))\s*(\d+(?:\.\d+)?)\s*%\s*من\s*(?:إجمالي\s*)?(?:الإيراد|الإيرادات)",
                norm,
            )
            if fee_match:
                facts.percent_fee_rules.append(
                    (doc.doc_id, locator, fee_match.group(1).strip(), Decimal(fee_match.group(2)))
                )
                _add_evidence(
                    facts,
                    "percent_fee_rule",
                    doc.doc_id,
                    locator,
                    fee_match.group(0),
                    {"fee": fee_match.group(1).strip(), "rate_pct": fee_match.group(2)},
                    unit="percent",
                )

            # Valuation formula & stated valuation (e.g., 6 × صافي ربح السنة الثانية + إيراد السنة الثانية ... 3,220,000)
            val_formula = re.search(
                r"(\d+(?:\.\d+)?)\s*[×x\*]\s*صافي ربح السنة الثانية\s*\+\s*إيراد السنة الثانية",
                norm,
            )
            if val_formula:
                stated_match = re.search(r"القيمة المعروضة\s*([\d,]+)", norm)
                if stated_match:
                    stated_val = parse_decimal(stated_match.group(1))
                    if stated_val is not None:
                        facts.valuation_claims.append(
                            (doc.doc_id, locator, Decimal(val_formula.group(1)), stated_val, val_formula.group(0))
                        )
                        _add_evidence(
                            facts,
                            "valuation_claim",
                            doc.doc_id,
                            locator,
                            stated_match.group(0),
                            str(stated_val),
                            unit="SAR",
                        )

            # Narrative minimum cash claim
            min_cash_match = re.search(r"أدنى رصيد(?:\s+بعد الإطلاق)?(?:\s+هو|\s+بأنه)?\s*([\d,]+)", norm)
            if min_cash_match:
                val = parse_decimal(min_cash_match.group(1))
                if val is not None:
                    facts.min_cash_claims.append((doc.doc_id, locator, val))
                    _add_evidence(
                        facts,
                        "min_cash_claim",
                        doc.doc_id,
                        locator,
                        min_cash_match.group(0),
                        str(val),
                        unit="SAR",
                    )

            # Unit cost rule (e.g., تكلفة دعم الجلسات 34 ريالًا لكل مشترك نشط في الشهر)
            unit_cost_match = re.search(
                r"تكلفة دعم الجلسات\s*(\d+(?:\.\d+)?)\s*(?:ريالًا|ريالاً|ريال)\s*لكل\s*مشترك",
                norm,
            )
            if unit_cost_match:
                rate = Decimal(unit_cost_match.group(1))
                facts.unit_cost_rules.append((doc.doc_id, locator, rate, "subscriber-month"))
                _add_evidence(
                    facts,
                    "unit_cost_rule",
                    doc.doc_id,
                    locator,
                    unit_cost_match.group(0),
                    str(rate),
                    unit="SAR/subscriber-month",
                )

            # Pitch deck rounded revenue / net profit (to check rounding accurately)
            if doc.doc_type == "pitch_deck":
                rev_m = re.search(
                    r"(?:الإيرادات|إيراد)\s+في\s+السنة\s+الثانية\s*(?:نحو|قرابة)?\s*([\d\.]+\s*مليون)",
                    norm,
                )
                if rev_m:
                    facts.pitch_rounded_revenues.append((doc.doc_id, locator, "السنة 2", rev_m.group(1)))
                np_m = re.search(
                    r"صافي\s+الربح\s*(?:نحو|قرابة)?\s*([\d\.]+\s*مليون)",
                    norm,
                )
                if np_m:
                    facts.pitch_rounded_net_profits.append((doc.doc_id, locator, "السنة 2", np_m.group(1)))

            # Team placeholders / missing founder info
            if re.search(r"(\[تستكمل\]|\[فارغ\]|قيد التحديد)", norm) and re.search(
                r"(المؤسسين|الخبرات|المسؤوليات|مسؤول التواصل|أدوار)", norm
            ):
                facts.team_placeholders.append((doc.doc_id, locator, raw_chunk[:140]))
                _add_evidence(
                    facts,
                    "team_details",
                    doc.doc_id,
                    locator,
                    raw_chunk[:100],
                    None,
                    status="missing",
                )
            elif re.search(r"(قيادة المنتج|إدارة التشغيل|تتولى إدارة المنتج|يتولى التشغيل)", norm):
                facts.named_founders_present = True

            # Commercial readiness signals
            if re.search(r"(المنتج|عنصر التميز|إعادة تهيئة|يساعد|تطوير منصة|تجمع معدات)", norm):
                facts.has_problem_and_innovation = True
            if re.search(r"(السوق الأول|الزبون الأول|تستهدف المرحلة الأولى|الاشتراك|يبيع المشروع|مدارس خاصة)", norm):
                facts.has_market_and_revenue_model = True
            if re.search(r"(الإطلاق في|النموذج الأولي|تجربة في|تجربة ميدانية|203\d)", norm):
                facts.has_execution_timeline = True

    return facts
