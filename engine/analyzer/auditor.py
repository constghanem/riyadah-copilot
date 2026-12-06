"""Deterministic rule auditor, Decimal arithmetic verifier, and readiness scorer."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from engine.checklist import RuleDefinition, RulesetBundle

from .extractor import ExtractedFacts
from .models import (
    CaseMetadata,
    DocumentRecord,
    Finding,
    ReadinessResult,
    RuleEvaluation,
)
from .normalization import is_acceptable_rounding

SEVERITY_ORDER = {"critical": 0, "important": 1, "improvement": 2}


def _find_table_value(
    table_map: dict[str, dict[str, Decimal]],
    row_keywords: list[str],
    period_keywords: list[str],
) -> tuple[str, str, Decimal] | None:
    for row_label, periods in table_map.items():
        if any(kw in row_label for kw in row_keywords):
            for p_label, val in periods.items():
                if any(pk in p_label for pk in period_keywords):
                    return row_label, p_label, val
    return None


def _fmt_dec(val: Decimal) -> str:
    if val == val.to_integral_value():
        return f"{int(val):,}"
    return f"{val:,.2f}"


def audit_package(
    metadata: CaseMetadata,
    docs: list[DocumentRecord],
    facts: ExtractedFacts,
    ruleset: RulesetBundle,
) -> tuple[list[Finding], list[RuleEvaluation], ReadinessResult]:
    """Run all official & internal rules and compute readiness score and coverage."""
    docs_by_id = {d.doc_id: d for d in docs}
    findings: list[Finding] = []
    evaluations: list[RuleEvaluation] = []
    seen_finding_rules: set[str] = set()

    def add_finding(finding: Finding) -> None:
        # Prevent penalizing the exact same rule twice across repeated files
        if finding.rule_id not in seen_finding_rules:
            seen_finding_rules.add(finding.rule_id)
            findings.append(finding)

    def eval_rule(rule_id: str, status: str, score_ratio: Decimal, note: str = "") -> None:
        r: RuleDefinition = ruleset.rules_by_id[rule_id]
        evaluations.append(
            RuleEvaluation(
                rule_id=r.rule_id,
                axis=r.axis,
                weight=r.weight,
                scope=r.scope,
                status=status,
                score_ratio=score_ratio,
                note=note,
            )
        )

    # ------------------------------------------------------------------
    # 1. COMPLETENESS AXIS (25 pts)
    # ------------------------------------------------------------------
    # 1a. MISSING_SUPPORT (official, 10 pts)
    d08 = docs_by_id.get("D08")
    if metadata.review_track == "undetermined":
        eval_rule("MISSING_SUPPORT", "unverifiable", Decimal("0"), "Review track undetermined.")
    elif d08 is None or d08.status == "missing":
        eval_rule("MISSING_SUPPORT", "failed", Decimal("0"), "D08 Support Letter missing.")
        resp = d08.responsible_party if d08 else "incubator"
        rem_ar = (
            "استكمال وإصدار خطاب الدعم من الحاضنة المكلفة متضمناً بيانات المشروع والمؤسسين ورقم النشاط."
            if resp == "incubator"
            else "إرفاق خطاب دعم معتمد من حاضنة أو جهة مشرفة مؤهلة."
        )
        rem_en = (
            "Request the assigned incubator to issue and attach the Support Letter with project, founder, and activity code details."
            if resp == "incubator"
            else "Attach an endorsed Support Letter from an accredited incubator or supervising entity."
        )
        add_finding(
            Finding(
                rule_id="MISSING_SUPPORT",
                severity="critical",
                scope="official",
                axis="completeness",
                title_ar="غياب خطاب الدعم الرسمي (D08)",
                title_en="Missing Official Support Letter (D08)",
                locator="D08",
                current_value="غير مرفق (missing)",
                reference_value="مطلوب رسمياً لمسار التسجيل للمنشآت الريادية",
                explanation_ar="خطاب الدعم من الجهة المشرفة أو الحاضنة متطلب رسمي أساسي في مسار التسجيل للمنشآت الريادية، والوثيقة غير مرفقة حالياً.",
                explanation_en="An official Support Letter from an accredited incubator/supervising entity is required for Entrepreneurial Establishment Registration and is currently missing.",
                remediation_ar=rem_ar,
                remediation_en=rem_en,
                evidence_refs=[{"doc_id": "D08", "status": "missing", "responsible_party": resp}],
            )
        )
    elif d08.status == "unreadable":
        eval_rule("MISSING_SUPPORT", "unverifiable", Decimal("0"), "D08 unreadable.")
    else:
        eval_rule("MISSING_SUPPORT", "passed", Decimal("1"), "D08 present.")

    # 1b. MISSING_CONDITIONAL_NOC (official, 8 pts)
    d07 = docs_by_id.get("D07")
    if metadata.applicant_profile == "individual_nonresident_in_ksa":
        eval_rule("MISSING_CONDITIONAL_NOC", "not_applicable", Decimal("0"), "Non-resident applicant; NOC not applicable.")
    elif metadata.applicant_profile == "undetermined":
        eval_rule("MISSING_CONDITIONAL_NOC", "unverifiable", Decimal("0"), "Applicant profile undetermined; applicability needs confirmation.")
    elif metadata.applicant_profile == "individual_resident_in_ksa":
        if d07 is None or d07.status == "missing":
            eval_rule("MISSING_CONDITIONAL_NOC", "failed", Decimal("0"), "D07 NOC missing for resident individual.")
            add_finding(
                Finding(
                    rule_id="MISSING_CONDITIONAL_NOC",
                    severity="critical",
                    scope="official",
                    axis="completeness",
                    title_ar="غياب خطاب عدم الممانعة للفرد المقيم (D07)",
                    title_en="Missing Conditional No-Objection Letter (D07)",
                    locator="D07",
                    current_value="غير مرفق (missing)",
                    reference_value="مطلوب رسمياً عند كون مقدم الطلب فرداً مقيماً في المملكة",
                    explanation_ar="صفة مقدم الطلب فرد مقيم في السعودية، مما يفعّل شرط إرفاق خطاب عدم الممانعة من جهة العمل الحالية.",
                    explanation_en="Applicant profile is an individual resident in KSA, which triggers the conditional requirement for a No-Objection Letter.",
                    remediation_ar="استخراج خطاب عدم ممانعة موقّع ومختوم من جهة العمل الحالية وإرفاقه مع صورة إقامة واضحة.",
                    remediation_en="Obtain a signed No-Objection Letter from the current employer/sponsor and attach it alongside a readable Iqama copy.",
                    evidence_refs=[{"doc_id": "D07", "applicant_profile": metadata.applicant_profile}],
                )
            )
        elif d07.status == "unreadable":
            eval_rule("MISSING_CONDITIONAL_NOC", "unverifiable", Decimal("0"), "D07 unreadable.")
        else:
            eval_rule("MISSING_CONDITIONAL_NOC", "passed", Decimal("1"), "D07 present.")
    else:
        eval_rule("MISSING_CONDITIONAL_NOC", "not_applicable", Decimal("0"), "Corporate applicant profile.")

    # 1c. INTERNAL_CORE_DOCS (internal, 5 pts)
    core_ids = ["D01", "D02", "D03", "D04", "D05"]
    present_core = [cid for cid in core_ids if cid in docs_by_id and docs_by_id[cid].status == "present"]
    unreadable_core = [cid for cid in core_ids if cid in docs_by_id and docs_by_id[cid].status == "unreadable"]
    if unreadable_core and not present_core:
        eval_rule("INTERNAL_CORE_DOCS", "unverifiable", Decimal("0"), f"Core docs unreadable: {unreadable_core}")
    elif len(present_core) == len(core_ids):
        eval_rule("INTERNAL_CORE_DOCS", "passed", Decimal("1"), "All D01-D05 present.")
    elif len(present_core) >= 3:
        eval_rule("INTERNAL_CORE_DOCS", "partial", Decimal("0.5"), f"Present core docs: {present_core}")
        missing_core = [cid for cid in core_ids if cid not in present_core]
        add_finding(
            Finding(
                rule_id="INTERNAL_CORE_DOCS",
                severity="important",
                scope="internal",
                axis="completeness",
                title_ar="نقص جزئي في مستندات حزمة المراجعة الداخلية",
                title_en="Partial Gap in Core Internal Review Documents",
                locator=", ".join(missing_core),
                current_value=f"موجود {len(present_core)} من 5",
                reference_value="D01–D05 (حزمة المراجعة الداخلية للحاضنة)",
                explanation_ar=f"المستندات التالية غير مكتملة أو غير مقروءة ضمن حزمة الإعداد الداخلية: {', '.join(missing_core)}.",
                explanation_en=f"The following internal preparation documents are missing or unreadable: {', '.join(missing_core)}.",
                remediation_ar="استكمال المستندات الناقصة أو إعادة رفع نسخة قابلة للقراءة قبل التقديم.",
                remediation_en="Attach the missing core documents or re-upload readable copies before submission.",
                evidence_refs=[{"missing_or_unreadable": missing_core}],
            )
        )
    else:
        eval_rule("INTERNAL_CORE_DOCS", "failed", Decimal("0"), f"Only {len(present_core)}/5 core docs present.")
        missing_core = [cid for cid in core_ids if cid not in present_core]
        add_finding(
            Finding(
                rule_id="INTERNAL_CORE_DOCS",
                severity="important",
                scope="internal",
                axis="completeness",
                title_ar="نقص في مستندات حزمة المراجعة الداخلية (D01–D05)",
                title_en="Missing Core Internal Review Package Documents",
                locator=", ".join(missing_core),
                current_value=f"موجود {len(present_core)} من 5",
                reference_value="D01–D05",
                explanation_ar=f"تفتقر الحزمة الداخلية إلى: {', '.join(missing_core)} (متطلب إعداد داخلي للحاضنة).",
                explanation_en=f"Core incubator package is missing: {', '.join(missing_core)} (internal preparation requirement).",
                remediation_ar="تجهيز وإرفاق المستندات الأساسية المطلوبة للمراجعة الداخلية.",
                remediation_en="Prepare and attach the missing core documents for internal review.",
                evidence_refs=[{"missing_or_unreadable": missing_core}],
            )
        )

    # 1d. INTERNAL_LOI_GAP (internal, 2 pts)
    d06 = docs_by_id.get("D06")
    if d06 is None or d06.status == "missing":
        eval_rule("INTERNAL_LOI_GAP", "failed", Decimal("0"), "D06 Letter of Intent missing (internal policy).")
        add_finding(
            Finding(
                rule_id="INTERNAL_LOI_GAP",
                severity="important",
                scope="internal",
                axis="completeness",
                title_ar="غياب خطاب النوايا (متطلب داخلي للحاضنة — D06)",
                title_en="Missing Letter of Intent (Incubator Internal Policy — D06)",
                locator="D06",
                current_value="غير مرفق (missing)",
                reference_value="بند من ملف الحاضنة الداخلي (لا يُنسب لوزارة الاستثمار)",
                explanation_ar="خطاب النوايا غير مرفق. يُصنّف هذا البند كمتطلب إعداد داخلي ضمن ملف الحاضنة ولا يُنسب كشرط رسمي عام للوزارة.",
                explanation_en="Letter of Intent (D06) is not attached. This is tracked as an incubator internal preparation requirement rather than a general MISA requirement.",
                remediation_ar="إعداد وتوقيع خطاب النوايا وفق نموذج الحاضنة الداخلي وإرفاقه في الحزمة.",
                remediation_en="Prepare and sign the Letter of Intent per incubator internal checklist and attach it.",
                evidence_refs=[{"doc_id": "D06", "scope": "internal"}],
            )
        )
    elif d06.status == "unreadable":
        eval_rule("INTERNAL_LOI_GAP", "unverifiable", Decimal("0"), "D06 unreadable.")
    else:
        eval_rule("INTERNAL_LOI_GAP", "passed", Decimal("1"), "D06 present.")

    # ------------------------------------------------------------------
    # 2. IDENTITY & CONSISTENCY AXIS (25 pts)
    # ------------------------------------------------------------------
    # 2a. ACTIVITY_CODE_MISSING (official, 7 pts)
    present_codes = [(doc_id, loc, code) for doc_id, loc, code in facts.activity_codes if code]
    missing_code_locs = [(doc_id, loc) for doc_id, loc, code in facts.activity_codes if code is None]

    valid_codes: list[tuple[str, str, str]] = []
    for doc_id, loc, code in present_codes:
        if code.startswith("FIX-"):
            if ruleset.allow_synthetic_codes and code in ruleset.allowed_synthetic_codes:
                valid_codes.append((doc_id, loc, code))
        else:
            valid_codes.append((doc_id, loc, code))

    if valid_codes and not missing_code_locs:
        eval_rule("ACTIVITY_CODE_MISSING", "passed", Decimal("1"), f"Activity code present: {valid_codes[0][2]}")
    elif not present_core:
        eval_rule("ACTIVITY_CODE_MISSING", "unverifiable", Decimal("0"), "No readable documents to verify activity code.")
    else:
        eval_rule("ACTIVITY_CODE_MISSING", "failed", Decimal("0"), "Activity code missing or unverified.")
        locs = ", ".join(sorted({d for d, _ in missing_code_locs} or {"D01", "D05"}))
        add_finding(
            Finding(
                rule_id="ACTIVITY_CODE_MISSING",
                severity="critical",
                scope="official",
                axis="identity_consistency",
                title_ar="غياب رقم النشاط الاقتصادي (ISIC)",
                title_en="Missing Economic Activity Code",
                locator=locs,
                current_value="غير محدد / فارغ",
                reference_value="رقم نشاط معتمد مطابق للدليل الرسمي وخطاب الدعم",
                explanation_ar="النشاط موصوف نصياً لكن رقم النشاط غير مذكور في الحزمة. لا يقترح النظام رقماً رسمياً من تلقاء نفسه دون مرجع رسمي.",
                explanation_en="The business activity is described in text, but no activity code is provided. The system does not fabricate an official code without an authoritative reference.",
                remediation_ar="تحديد رقم النشاط الرسمي المطابق من الدليل الوطني للأنشطة الاقتصادية (ISIC4) وتوحيده في خطة الأعمال والنموذج المختصر وخطاب الدعم.",
                remediation_en="Select the authoritative ISIC4 activity code from the official directory and align it across the Business Plan, Startup Brief, and Support Letter.",
                evidence_refs=[{"missing_in": locs}],
            )
        )

    # 2b. ENTITY_STATUS_MISMATCH (internal, 6 pts)
    statuses_set = {st for _, _, st in facts.entity_statuses}
    if len(statuses_set) > 1:
        eval_rule("ENTITY_STATUS_MISMATCH", "failed", Decimal("0"), "Conflicting entity formation status across documents.")
        uf_docs = sorted({d for d, _, s in facts.entity_statuses if s == "under_formation"})
        reg_docs = sorted({d for d, _, s in facts.entity_statuses if s == "registered"})
        add_finding(
            Finding(
                rule_id="ENTITY_STATUS_MISMATCH",
                severity="critical",
                scope="internal",
                axis="identity_consistency",
                title_ar="تعارض حالة تأسيس الشركة بين المستندات",
                title_en="Conflicting Entity Formation Status Across Documents",
                locator=f"{', '.join(uf_docs)} مقابل {', '.join(reg_docs)}",
                current_value=f"قيد التأسيس/حجز اسم ({', '.join(uf_docs)}) مقابل شركة مسجلة ({', '.join(reg_docs)})",
                reference_value="يجب حسم الحالة القانونية وتوحيدها عبر كافة المستندات",
                explanation_ar=f"تصف المستندات ({', '.join(uf_docs)}) المنشأة بأنها مزمع تأسيسها أو حجز اسم، بينما تصفها ({', '.join(reg_docs)}) بأنها شركة مسجلة بالفعل.",
                explanation_en=f"Documents ({', '.join(uf_docs)}) describe the entity as under formation / reserved name, whereas ({', '.join(reg_docs)}) describe it as an already registered company.",
                remediation_ar="توحيد وصف حالة المنشأة القانونية في جميع ملفات الحزمة بما يطابق الوضع الفعلي المعتمد في السجل أو حجز الاسم.",
                remediation_en="Align the legal entity status across all package documents to reflect the actual legal state (under formation vs registered).",
                evidence_refs=[{"under_formation": uf_docs, "registered": reg_docs}],
                needs_user_resolution=True,
            )
        )
    elif len(statuses_set) == 1:
        eval_rule("ENTITY_STATUS_MISMATCH", "passed", Decimal("1"), "Entity status consistent.")
    else:
        eval_rule("ENTITY_STATUS_MISMATCH", "unverifiable", Decimal("0"), "Entity status not detected.")

    # 2c. OWNERSHIP_CONSISTENCY (internal, 6 pts)
    unique_splits = {sp for _, _, sp in facts.ownership_splits}
    if len(unique_splits) > 1:
        eval_rule("OWNERSHIP_CONSISTENCY", "failed", Decimal("0"), "Conflicting ownership splits across documents.")
        locs = ", ".join(sorted({d for d, _, _ in facts.ownership_splits}))
        add_finding(
            Finding(
                rule_id="OWNERSHIP_CONSISTENCY",
                severity="critical",
                scope="internal",
                axis="identity_consistency",
                title_ar="تعارض حصص الملكية بين المستندات",
                title_en="Ownership Split Mismatch Across Documents",
                locator=locs,
                current_value=" ; ".join("/".join(f"{x}%" for x in sp) for sp in sorted(unique_splits)),
                reference_value="تطابق تام دون سماحية تقريب",
                explanation_ar="ظهرت نسب ملكية مختلفة بين مستندات الحزمة. لا تُطبق أي سماحية تقريب على حصص الملكية.",
                explanation_en="Different ownership percentages appear across package documents. Zero rounding tolerance applies to ownership shares.",
                remediation_ar="اعتماد جدول الحصص المرجعي وتصحيح جميع المستندات المخالفة لتتطابق بنسبة 100%.",
                remediation_en="Confirm the authoritative cap table and align ownership percentages across all documents.",
                evidence_refs=[{"splits": [list(map(str, sp)) for sp in sorted(unique_splits)]}],
                needs_user_resolution=True,
            )
        )
    elif len(unique_splits) == 1:
        eval_rule("OWNERSHIP_CONSISTENCY", "passed", Decimal("1"), "Ownership split consistent.")
    else:
        eval_rule("OWNERSHIP_CONSISTENCY", "unverifiable", Decimal("0"), "Ownership split not extracted.")

    # 2d. PRODUCT_SCOPE_MISMATCH (internal, 6 pts)
    unique_scopes = {(m, t) for _, _, m, t, _ in facts.product_scopes}
    if len(unique_scopes) > 1:
        eval_rule("PRODUCT_SCOPE_MISMATCH", "failed", Decimal("0"), "Conflicting product launch scope.")
        details = [f"{doc_id} ({loc}): {m} وحدة / {t} مسار" for doc_id, loc, m, t, _ in facts.product_scopes]
        locs = ", ".join(sorted({d for d, _, _, _, _ in facts.product_scopes}))
        add_finding(
            Finding(
                rule_id="PRODUCT_SCOPE_MISMATCH",
                severity="important",
                scope="internal",
                axis="identity_consistency",
                title_ar="تعارض نطاق الإطلاق ومكتبة المنتج بين العرض والمستندات",
                title_en="Product Launch Scope Mismatch Between Pitch Deck and Core Documents",
                locator=locs,
                current_value=" | ".join(details),
                reference_value="نطاق إطلاق موحّد عبر D01 وD03 وD05 وD06",
                explanation_ar="توجد قيم مختلفة لعدد وحدات ومسارات الإطلاق بين عرض المستثمرين وبقية مستندات الحزمة.",
                explanation_en="Launch library module and track counts differ between the Pitch Deck and the rest of the package documents.",
                remediation_ar="توحيد عدد الوحدات والمسارات المستهدفة للإطلاق في عرض المستثمرين وخطة الأعمال والنموذج المختصر وخطاب النوايا.",
                remediation_en="Harmonize the launch module and track counts across the Pitch Deck, Business Plan, Startup Brief, and Letter of Intent.",
                evidence_refs=[
                    {"doc_id": d, "locator": l, "modules": m, "tracks": t, "raw": r}
                    for d, l, m, t, r in facts.product_scopes
                ],
                needs_user_resolution=True,
            )
        )
    elif len(unique_scopes) == 1 or facts.has_problem_and_innovation:
        eval_rule("PRODUCT_SCOPE_MISMATCH", "passed", Decimal("1"), "Product scope consistent.")
    else:
        eval_rule("PRODUCT_SCOPE_MISMATCH", "unverifiable", Decimal("0"), "Product scope not found.")

    # ------------------------------------------------------------------
    # 3. FINANCIAL ACCURACY AXIS (25 pts)
    # ------------------------------------------------------------------
    ref_doc_id = metadata.financial_reference_doc_id
    d04_table = facts.financial_tables.get("D04", {})
    d02_table = facts.financial_tables.get("D02", {})
    fin_table = facts.financial_tables.get(ref_doc_id, {}) if ref_doc_id else (d04_table or d02_table)

    # Check unresolved financial source conflict if user did NOT set a reference doc
    if ref_doc_id is None and d04_table and d02_table:
        rev_d04 = _find_table_value(d04_table, ["إجمالي الإيراد", "الإيراد"], ["السنة 2", "السنة الثانية"])
        rev_d02 = _find_table_value(d02_table, ["إجمالي الإيراد", "الإيراد"], ["السنة 2", "السنة الثانية"])
        if rev_d04 and rev_d02 and rev_d04[2] != rev_d02[2]:
            add_finding(
                Finding(
                    rule_id="UNRESOLVED_FINANCIAL_REFERENCE",
                    severity="critical",
                    scope="internal",
                    axis="financial_accuracy",
                    title_ar="تعارض مالي دون تحديد مرجع الأرقام المعتمد",
                    title_en="Conflicting Financial Figures Without Designated Reference Document",
                    locator="D04 مقابل D02",
                    current_value=f"D04: {_fmt_dec(rev_d04[2])} مقابل D02: {_fmt_dec(rev_d02[2])}",
                    reference_value=None,
                    explanation_ar="تعارضت أرقام الإيراد بين D04 وD02 ولم يحدد المستخدم المرجع المالي المعتمد. لا يختار النظام تلقائياً الأحدث أو الأكثر تكراراً.",
                    explanation_en="Revenue figures conflict between D04 and D02 with no user-designated financial reference. The system does not auto-select a source.",
                    remediation_ar="تحديد المستند المالي المرجعي (مثل D04) وتوحيد القيم المخالفة وفقاً له.",
                    remediation_en="Designate the authoritative financial reference document (e.g., D04) and reconcile conflicting documents.",
                    evidence_refs=[{"D04": str(rev_d04[2]), "D02": str(rev_d02[2])}],
                    needs_user_resolution=True,
                )
            )

    # 3a. FORMULA_MISMATCH (internal, 8 pts)
    formula_errors: list[dict[str, Any]] = []
    if fin_table:
        # Check percentage fee rules (e.g., 3% warranty/payment fee, 2% collection fee)
        for doc_id, loc, fee_kw, rate_pct in facts.percent_fee_rules:
            target_table = facts.financial_tables.get(doc_id, fin_table)
            rev_row = next((k for k in target_table if "إجمالي الإيراد" in k or k == "الإيراد"), None)
            fee_row = next((k for k in target_table if fee_kw in k or "رسوم" in k), None)
            if rev_row and fee_row:
                for period, rev_val in target_table[rev_row].items():
                    if period in target_table[fee_row]:
                        stated_fee = target_table[fee_row][period]
                        expected_fee = (rev_val * rate_pct / Decimal("100")).quantize(
                            Decimal("0.01"), rounding=ROUND_HALF_UP
                        )
                        if expected_fee != stated_fee:
                            diff = expected_fee - stated_fee
                            formula_errors.append(
                                {
                                    "doc_id": doc_id,
                                    "period": period,
                                    "rule": f"{fee_kw} ({rate_pct}%)",
                                    "expected": expected_fee,
                                    "stated": stated_fee,
                                    "diff": abs(diff),
                                    "formula": f"{_fmt_dec(rev_val)} × {rate_pct}% = {_fmt_dec(expected_fee)}",
                                }
                            )

        # Check qty * price = revenue (e.g., موقع–شهر * سعر موقع–شهر = الإيراد)
        qty_row = next((k for k in fin_table if "موقع–شهر" in k and "سعر" not in k), None)
        price_row = next((k for k in fin_table if "سعر موقع–شهر" in k), None)
        rev_row = next((k for k in fin_table if k == "الإيراد" or "إجمالي الإيراد" in k), None)
        if qty_row and price_row and rev_row:
            for period, qty_val in fin_table[qty_row].items():
                if period in fin_table[price_row] and period in fin_table[rev_row]:
                    expected_rev = qty_val * fin_table[price_row][period]
                    stated_rev = fin_table[rev_row][period]
                    if expected_rev != stated_rev:
                        formula_errors.append(
                            {
                                "doc_id": ref_doc_id or "D04",
                                "period": period,
                                "rule": "qty * price = revenue",
                                "expected": expected_rev,
                                "stated": stated_rev,
                                "diff": abs(expected_rev - stated_rev),
                                "formula": f"{_fmt_dec(qty_val)} × {_fmt_dec(fin_table[price_row][period])} = {_fmt_dec(expected_rev)}",
                            }
                        )

        # Check pitch deck rounded figures ONLY flag if rounding is NOT acceptable
        rev_y2 = _find_table_value(fin_table, ["إجمالي الإيراد", "الإيراد"], ["السنة 2", "السنة الثانية"])
        if rev_y2:
            for p_doc, p_loc, _, raw_disp in facts.pitch_rounded_revenues:
                if not is_acceptable_rounding(rev_y2[2], raw_disp):
                    formula_errors.append(
                        {
                            "doc_id": p_doc,
                            "period": "السنة 2",
                            "rule": "pitch_revenue_rounding",
                            "expected": rev_y2[2],
                            "stated": raw_disp,
                            "diff": "mismatch",
                            "formula": f"{p_loc}: '{raw_disp}' vs {_fmt_dec(rev_y2[2])}",
                        }
                    )

        np_y2 = _find_table_value(fin_table, ["صافي الربح"], ["السنة 2", "السنة الثانية"])
        if np_y2:
            for p_doc, p_loc, _, raw_disp in facts.pitch_rounded_net_profits:
                if not is_acceptable_rounding(np_y2[2], raw_disp):
                    formula_errors.append(
                        {
                            "doc_id": p_doc,
                            "period": "السنة 2",
                            "rule": "pitch_net_profit_rounding",
                            "expected": np_y2[2],
                            "stated": raw_disp,
                            "diff": "mismatch",
                            "formula": f"{p_loc}: '{raw_disp}' vs {_fmt_dec(np_y2[2])}",
                        }
                    )

        if formula_errors:
            eval_rule("FORMULA_MISMATCH", "failed", Decimal("0"), f"{len(formula_errors)} formula mismatch(es).")
            first = formula_errors[0]
            add_finding(
                Finding(
                    rule_id="FORMULA_MISMATCH",
                    severity="critical",
                    scope="internal",
                    axis="financial_accuracy",
                    title_ar="خطأ حسابي في معادلة الجدول المالي",
                    title_en="Arithmetic Formula Mismatch in Financial Table",
                    locator=f"{first['doc_id']} — {first['period']}",
                    current_value=f"{_fmt_dec(first['stated']) if isinstance(first['stated'], Decimal) else first['stated']} ريال",
                    reference_value=f"{_fmt_dec(first['expected']) if isinstance(first['expected'], Decimal) else first['expected']} ريال ({first['formula']})",
                    explanation_ar=f"عند إعادة الحساب بدقة Decimal لقاعدة ({first['rule']}) في {first['period']}: الناتج الصحيح {first['formula']} بينما القيمة المدرجة {_fmt_dec(first['stated']) if isinstance(first['stated'], Decimal) else first['stated']} بفارق {_fmt_dec(first['diff']) if isinstance(first['diff'], Decimal) else first['diff']}.",
                    explanation_en=f"Decimal recalculation for ({first['rule']}) in {first['period']} yields {first['formula']}, whereas the table states {_fmt_dec(first['stated']) if isinstance(first['stated'], Decimal) else first['stated']} (difference: {_fmt_dec(first['diff']) if isinstance(first['diff'], Decimal) else first['diff']}).",
                    remediation_ar="تصحيح المعادلة والقيمة في نموذج التحليل المالي وتحديث المجاميع وصافي الربح المتأثر بها.",
                    remediation_en="Correct the formula and stated value in the Financial Analysis model and cascade updates to totals and net profit.",
                    evidence_refs=[
                        {k: str(v) for k, v in err.items()} for err in formula_errors
                    ],
                )
            )
        else:
            eval_rule("FORMULA_MISMATCH", "passed", Decimal("1"), "All verifiable financial formulas passed.")
    else:
        eval_rule("FORMULA_MISMATCH", "unverifiable", Decimal("0"), "No financial table available for formula audit.")

    # 3b. VALUATION_MISMATCH (internal, 6 pts, conditional on valuation formula present)
    if facts.valuation_claims and fin_table:
        rev_y2 = _find_table_value(fin_table, ["إجمالي الإيراد", "الإيراد"], ["السنة 2", "السنة الثانية"])
        np_y2 = _find_table_value(fin_table, ["صافي الربح"], ["السنة 2", "السنة الثانية"])
        if rev_y2 and np_y2:
            v_doc, v_loc, mult, stated_val, formula_txt = facts.valuation_claims[0]
            expected_val = (mult * np_y2[2] + rev_y2[2]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if expected_val != stated_val:
                diff = abs(expected_val - stated_val)
                eval_rule("VALUATION_MISMATCH", "failed", Decimal("0"), f"Valuation mismatch: {stated_val} vs {expected_val}")
                add_finding(
                    Finding(
                        rule_id="VALUATION_MISMATCH",
                        severity="critical",
                        scope="internal",
                        axis="financial_accuracy",
                        title_ar="تعارض قيمة التقييم الاسترشادي مع المعادلة المكتوبة",
                        title_en="Valuation Figure Mismatch Against Stated Formula",
                        locator=f"{v_loc} و{ref_doc_id or 'D04'} السنة 2",
                        current_value=f"{_fmt_dec(stated_val)} ريال",
                        reference_value=f"{_fmt_dec(expected_val)} ريال ({mult} × {_fmt_dec(np_y2[2])} + {_fmt_dec(rev_y2[2])})",
                        explanation_ar=f"بتطبيق المعادلة المكتوبة «{formula_txt}» على أرقام السنة الثانية في المرجع المالي: {mult} × {_fmt_dec(np_y2[2])} + {_fmt_dec(rev_y2[2])} = {_fmt_dec(expected_val)} ريال، بينما القيمة المعروضة في الشريحة {_fmt_dec(stated_val)} ريال (فارق {_fmt_dec(diff)} ريال).",
                        explanation_en=f"Applying the stated formula to Year 2 reference figures yields {mult} × {_fmt_dec(np_y2[2])} + {_fmt_dec(rev_y2[2])} = {_fmt_dec(expected_val)} SAR, versus {_fmt_dec(stated_val)} SAR shown in the slide (difference: {_fmt_dec(diff)} SAR).",
                        remediation_ar="تحديث رقم التقييم الاسترشادي في عرض المستثمرين ليتطابق مع المعادلة أو توضيح أي تعديلات إضافية صراحةً.",
                        remediation_en="Update the Pitch Deck valuation figure to match the written formula or explicitly document any adjustment.",
                        evidence_refs=[
                            {
                                "slide_locator": v_loc,
                                "stated": str(stated_val),
                                "expected": str(expected_val),
                                "diff": str(diff),
                            }
                        ],
                    )
                )
            else:
                eval_rule("VALUATION_MISMATCH", "passed", Decimal("1"), "Valuation matches formula.")
        else:
            eval_rule("VALUATION_MISMATCH", "unverifiable", Decimal("0"), "Missing Y2 revenue/net profit for valuation check.")
    else:
        eval_rule("VALUATION_MISMATCH", "not_applicable", Decimal("0"), "No valuation formula present in package.")

    # 3c. MIN_CASH_MISMATCH (internal, 6 pts, conditional on cash table present)
    if facts.cash_table_entries and facts.min_cash_claims:
        lowest_entry = min(facts.cash_table_entries, key=lambda x: x[3])
        lowest_doc, lowest_loc, lowest_period, lowest_val = lowest_entry
        mismatched_claims = [c for c in facts.min_cash_claims if c[2] != lowest_val]
        if mismatched_claims:
            eval_rule("MIN_CASH_MISMATCH", "failed", Decimal("0"), "Narrative min cash contradicts periodic cash table.")
            claim_docs = ", ".join(sorted({c[0] for c in mismatched_claims}))
            claimed_val = mismatched_claims[0][2]
            add_finding(
                Finding(
                    rule_id="MIN_CASH_MISMATCH",
                    severity="critical",
                    scope="internal",
                    axis="financial_accuracy",
                    title_ar="تعارض وصف أدنى رصيد نقدي مع الجدول الربع سنوي",
                    title_en="Minimum Cash Balance Claim Contradicts Quarterly Cash Table",
                    locator=f"{claim_docs} مقابل {lowest_loc}",
                    current_value=f"{_fmt_dec(claimed_val)} ريال (في النص)",
                    reference_value=f"{_fmt_dec(lowest_val)} ريال (أدنى رصيد ربع سنوي ظاهر: {lowest_period})",
                    explanation_ar=f"يذكر النص في {claim_docs} أن أدنى رصيد نقدي بعد الإطلاق هو {_fmt_dec(claimed_val)} ريال، بينما يظهر في جدول التدفق النقدي ({lowest_loc}) رصيد ربع سنوي أقل يبلغ {_fmt_dec(lowest_val)} ريال في «{lowest_period}». ملاحظة: هذا يثبت أدنى رصيد ربع سنوي ظاهر فقط ولا يثبت أدنى رصيد شهري.",
                    explanation_en=f"Narrative text in {claim_docs} states the post-launch minimum cash balance is {_fmt_dec(claimed_val)} SAR, whereas the quarterly cash table ({lowest_loc}) shows a lower balance of {_fmt_dec(lowest_val)} SAR in '{lowest_period}'. Note: this proves the lowest observed quarterly balance only and does not claim knowledge of monthly minimums.",
                    remediation_ar="تحديث وصف أدنى رصيد نقدي في دراسة الجدوى والتحليل المالي ليعكس الأدنى الفعلي في الجدول، مع توضيح أن القياس ربع سنوي.",
                    remediation_en="Update the minimum cash narrative in the Feasibility Study and Financial Analysis to match the observed quarterly table minimum, noting quarterly granularity.",
                    evidence_refs=[
                        {
                            "claimed": str(claimed_val),
                            "observed_quarterly_min": str(lowest_val),
                            "period": lowest_period,
                        }
                    ],
                )
            )
        else:
            eval_rule("MIN_CASH_MISMATCH", "passed", Decimal("1"), "Min cash claim matches table.")
    else:
        eval_rule("MIN_CASH_MISMATCH", "not_applicable", Decimal("0"), "No periodic cash table + narrative claim pair.")

    # 3d. UNIT_COST_MISMATCH (internal, 5 pts, conditional on unit cost rule present)
    if facts.unit_cost_rules and facts.unit_volume_and_cost:
        u_doc, u_loc, unit_rate, unit_lbl = facts.unit_cost_rules[0]
        v_doc, v_loc, volume, stated_cost = facts.unit_volume_and_cost[0]
        expected_cost = (volume * unit_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if expected_cost != stated_cost:
            diff = abs(expected_cost - stated_cost)
            eval_rule("UNIT_COST_MISMATCH", "failed", Decimal("0"), f"Unit cost mismatch: {expected_cost} vs {stated_cost}")
            add_finding(
                Finding(
                    rule_id="UNIT_COST_MISMATCH",
                    severity="critical",
                    scope="internal",
                    axis="financial_accuracy",
                    title_ar="تعارض تكلفة الوحدة مع إجمالي تكلفة دعم الجلسات",
                    title_en="Unit Cost Multiplication Mismatch",
                    locator=f"{u_loc} و{v_loc}",
                    current_value=f"{_fmt_dec(stated_cost)} ريال",
                    reference_value=f"{_fmt_dec(expected_cost)} ريال ({_fmt_dec(volume)} × {_fmt_dec(unit_rate)})",
                    explanation_ar=f"بضرب حجم التشغيل ({_fmt_dec(volume)} مشترك–شهر) في تكلفة الوحدة ({_fmt_dec(unit_rate)} ريال) يكون الناتج {_fmt_dec(expected_cost)} ريال، مقابل {_fmt_dec(stated_cost)} ريال المدرجة في الجدول بفارق {_fmt_dec(diff)} ريال.",
                    explanation_en=f"Multiplying volume ({_fmt_dec(volume)} subscriber-months) by stated unit cost ({_fmt_dec(unit_rate)} SAR) yields {_fmt_dec(expected_cost)} SAR, versus {_fmt_dec(stated_cost)} SAR in the table (difference: {_fmt_dec(diff)} SAR).",
                    remediation_ar="توحيد تكلفة الوحدة أو تصحيح إجمالي تكلفة دعم الجلسات في الجدول المالي ودراسة الجدوى.",
                    remediation_en="Reconcile the unit cost assumption or correct the total session support cost in the Feasibility Study and Financial Analysis.",
                    evidence_refs=[
                        {
                            "volume": str(volume),
                            "unit_rate": str(unit_rate),
                            "expected": str(expected_cost),
                            "stated": str(stated_cost),
                            "diff": str(diff),
                        }
                    ],
                )
            )
        else:
            eval_rule("UNIT_COST_MISMATCH", "passed", Decimal("1"), "Unit cost matches.")
    else:
        eval_rule("UNIT_COST_MISMATCH", "not_applicable", Decimal("0"), "No unit cost rule + volume pair.")

    # ------------------------------------------------------------------
    # 4. COMMERCIAL READINESS AXIS (15 pts)
    # ------------------------------------------------------------------
    if not present_core:
        eval_rule("COMMERCIAL_PROBLEM_INNOVATION", "unverifiable", Decimal("0"), "No core docs.")
        eval_rule("COMMERCIAL_MARKET_MODEL", "unverifiable", Decimal("0"), "No core docs.")
    else:
        eval_rule(
            "COMMERCIAL_PROBLEM_INNOVATION",
            "passed" if facts.has_problem_and_innovation else "partial",
            Decimal("1") if facts.has_problem_and_innovation else Decimal("0.5"),
            "Innovation/product description assessed.",
        )
        eval_rule(
            "COMMERCIAL_MARKET_MODEL",
            "passed" if facts.has_market_and_revenue_model else "partial",
            Decimal("1") if facts.has_market_and_revenue_model else Decimal("0.5"),
            "Market/revenue model assessed.",
        )

    # ------------------------------------------------------------------
    # 5. TEAM & EXECUTION AXIS (10 pts)
    # ------------------------------------------------------------------
    if facts.team_placeholders:
        eval_rule("TEAM_DETAILS_MISSING", "failed", Decimal("0"), "Founder/team fields contain blank placeholders.")
        locs = ", ".join(sorted({d for d, _, _ in facts.team_placeholders}))
        add_finding(
            Finding(
                rule_id="TEAM_DETAILS_MISSING",
                severity="important",
                scope="internal",
                axis="team_execution",
                title_ar="نقص بيانات المؤسسين والأدوار والخبرات",
                title_en="Incomplete Founder Names, Roles & Experience Details",
                locator=locs,
                current_value="حقول فارغة أو قيد الاستكمال ([تستكمل] / [فارغ])",
                reference_value="أسماء المؤسسين، أدوارهم، خبراتهم، ومسؤول التواصل مكتملة",
                explanation_ar=f"تحتوي المستندات ({locs}) على حقول غير مكتملة لأسماء المؤسسين أو خبراتهم أو مسؤولياتهم أو مسؤول التواصل.",
                explanation_en=f"Documents ({locs}) contain blank or placeholder entries for founder names, experience, roles, or primary contact.",
                remediation_ar="استكمال أسماء المؤسسين وسيرهم المختصرة وتحديد الأدوار ومسؤول التواصل في خطة الأعمال والعرض والنموذج المختصر.",
                remediation_en="Complete founder names, bios, role assignments, and contact details across the Business Plan, Pitch Deck, and Startup Brief.",
                evidence_refs=[{"doc_id": d, "locator": l} for d, l, _ in facts.team_placeholders],
            )
        )
    elif facts.named_founders_present:
        eval_rule("TEAM_DETAILS_MISSING", "passed", Decimal("1"), "Named founders and roles present.")
    else:
        eval_rule("TEAM_DETAILS_MISSING", "unverifiable", Decimal("0"), "Team details not found.")

    if not present_core:
        eval_rule("EXECUTION_TIMELINE", "unverifiable", Decimal("0"), "No core docs.")
    else:
        eval_rule(
            "EXECUTION_TIMELINE",
            "passed" if facts.has_execution_timeline else "partial",
            Decimal("1") if facts.has_execution_timeline else Decimal("0.5"),
            "Execution timeline assessed.",
        )

    # Sort findings by severity (critical -> important -> improvement), then scope (official first)
    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), 0 if f.scope == "official" else 1, f.rule_id))

    readiness = compute_readiness(evaluations, findings, ruleset)
    return findings, evaluations, readiness


def compute_readiness(
    evaluations: list[RuleEvaluation],
    findings: list[Finding],
    ruleset: RulesetBundle,
) -> ReadinessResult:
    """Compute Readiness Score & Coverage per SPEC Section 3.5 (single final rounding)."""
    earned = Decimal("0")
    evaluable = Decimal("0")
    applicable = Decimal("0")
    official_unresolved = False

    axis_stats: dict[str, dict[str, Decimal]] = {
        axis: {
            "earned": Decimal("0"),
            "evaluable": Decimal("0"),
            "applicable": Decimal("0"),
        }
        for axis in ruleset.axes
    }

    for ev in evaluations:
        w = Decimal(ev.weight)
        if ev.status == "not_applicable":
            continue
        applicable += w
        axis_stats[ev.axis]["applicable"] += w

        if ev.status == "unverifiable":
            if ev.scope == "official":
                official_unresolved = True
            continue

        evaluable += w
        earned_ev = w * ev.score_ratio
        earned += earned_ev
        axis_stats[ev.axis]["evaluable"] += w
        axis_stats[ev.axis]["earned"] += earned_ev

    critical_pending = any(f.severity == "critical" for f in findings)

    coverage_dec = (
        (Decimal("100") * evaluable / applicable).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if applicable > 0
        else Decimal("0.0")
    )

    if evaluable == 0:
        score_val: float | None = None
        status = "unavailable"
        status_ar = "درجة غير متاحة"
        status_en = "Score Unavailable"
    else:
        score_dec = (Decimal("100") * earned / evaluable).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        score_val = float(score_dec)
        if critical_pending or official_unresolved:
            status = "needs_completion"
            status_ar = "يحتاج استكمالًا قبل التقديم"
            status_en = "Needs Completion Before Submission"
        else:
            status = "ready"
            status_ar = "جاهز للمراجعة النهائية والتقديم"
            status_en = "Ready for Final Review & Submission"

    axis_breakdown: dict[str, dict[str, Any]] = {}
    for axis, meta in ruleset.axes.items():
        st = axis_stats[axis]
        axis_score = (
            float((Decimal("100") * st["earned"] / st["evaluable"]).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
            if st["evaluable"] > 0
            else None
        )
        axis_cov = (
            float((Decimal("100") * st["evaluable"] / st["applicable"]).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
            if st["applicable"] > 0
            else 0.0
        )
        axis_breakdown[axis] = {
            "label_ar": meta["label_ar"],
            "label_en": meta["label_en"],
            "max_points": meta["max_points"],
            "earned_points": float(st["earned"]),
            "evaluable_points": float(st["evaluable"]),
            "applicable_points": float(st["applicable"]),
            "score": axis_score,
            "coverage": axis_cov,
        }

    return ReadinessResult(
        score=score_val,
        coverage=float(coverage_dec),
        status=status,
        status_ar=status_ar,
        status_en=status_en,
        earned_points=float(earned),
        evaluable_points=float(evaluable),
        applicable_points=float(applicable),
        critical_pending=critical_pending,
        official_unresolved=official_unresolved,
        axis_breakdown=axis_breakdown,
    )
