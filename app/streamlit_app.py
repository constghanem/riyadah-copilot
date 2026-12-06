"""Riyadah Copilot — Bilingual (Arabic RTL / English) Streamlit Application."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

# Ensure repo root is importable when running `streamlit run app/streamlit_app.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engine.analyzer.models import CaseMetadata  # noqa: E402
from engine.pipeline import review_synthetic_case, review_uploaded_package  # noqa: E402
from engine.report import render_markdown_report  # noqa: E402

load_dotenv()

EXAMPLES_DIR = REPO_ROOT / "examples"
EXAMPLE_CASES = {
    "MIX-01 — مدار مشاغل | Madar Workbench": EXAMPLES_DIR / "01-Madar-Workbench.md",
    "MIX-02 — مربط التعلّم | Mirbat Learning": EXAMPLES_DIR / "02-Mirbat-Learning.md",
    "MIX-03 — نَسَب الموارد | Nasab Resource": EXAMPLES_DIR / "03-Nasab-Resource.md",
}

st.set_page_config(
    page_title="Riyadah Copilot | مساعد التسجيل للمنشآت الريادية",
    page_icon="🇸🇦",
    layout="wide",
)


def inject_direction_css(is_rtl: bool) -> None:
    direction = "rtl" if is_rtl else "ltr"
    align = "right" if is_rtl else "left"
    st.markdown(
        f"""
        <style>
        .main, .stApp {{
            direction: {direction};
            text-align: {align};
        }}
        .stMarkdown, .stAlert, .stExpander {{
            direction: {direction};
            text-align: {align};
        }}
        .badge-official {{
            background-color: #1f4e79; color: white; padding: 2px 8px;
            border-radius: 4px; font-size: 0.8em; font-weight: 600;
        }}
        .badge-internal {{
            background-color: #5c6b73; color: white; padding: 2px 8px;
            border-radius: 4px; font-size: 0.8em; font-weight: 600;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def is_real_docs_upload_enabled() -> bool:
    """Enforce explicit opt-in before accepting uploaded files."""
    return os.getenv("RIYADAH_ALLOW_REAL_DOCS", "false").strip().lower() == "true"


def main() -> None:
    lang_choice = st.sidebar.radio(
        "اللغة / Language",
        options=["العربية (RTL)", "English (LTR)"],
        index=0,
    )
    is_ar = lang_choice.startswith("العربية")
    inject_direction_css(is_ar)

    if is_ar:
        st.title("مساعد التسجيل للمنشآت الريادية — Riyadah Copilot")
        st.caption(
            "مراجعة تحضيرية لملفات رواد الأعمال قبل التقديم على مسار التسجيل للمنشآت الريادية لدى وزارة الاستثمار السعودية | مدعوم بـ Grok API"
        )
        st.info(
            "تنبيه مهم: درجة الجاهزية تقييم تحضيري داخلي فقط، وقرار التسجيل والترخيص من اختصاص وزارة الاستثمار السعودية وحده."
        )
    else:
        st.title("Riyadah Copilot — Saudi Entrepreneurial Registration Reviewer")
        st.caption(
            "Pre-submission audit for Saudi MISA Entrepreneurial Establishment Registration packages | Powered by xAI Grok API"
        )
        st.info(
            "Notice: Readiness scores are internal preparatory indicators only. Official registration decisions belong solely to the Ministry of Investment (MISA)."
        )

    st.sidebar.divider()
    source_mode = st.sidebar.radio(
        "مصدر الحزمة / Package Source",
        options=["حالات تجريبية وهمية (Examples)" if is_ar else "Synthetic Example Cases",
                 "رفع ملفات (PDF / DOCX / MD)" if is_ar else "Upload Files (PDF / DOCX / MD)"],
    )

    grok_mode_label = st.sidebar.selectbox(
        "محرك الملخص التنفيذي / Summary Engine",
        options=["mock (بدون مفتاح API / Offline)", "live (xAI Grok API via XAI_API_KEY)"],
        index=0,
    )
    grok_mode = "mock" if grok_mode_label.startswith("mock") else "live"

    if grok_mode == "live" and not os.getenv("XAI_API_KEY"):
        st.sidebar.warning(
            "متغير البيئة XAI_API_KEY غير مضبوط؛ سيعرض النظام التقرير الحسابي والجرد مع إشعار تعذّر Grok."
            if is_ar
            else "XAI_API_KEY is not set; deterministic audit & inventory will still run with an explicit Grok failure notice."
        )

    report = None

    if source_mode.startswith("حالات") or source_mode.startswith("Synthetic"):
        selected_label = st.sidebar.selectbox(
            "اختر حالة تجريبية / Select Example Case",
            options=list(EXAMPLE_CASES.keys()),
        )
        fin_ref_opt = st.sidebar.selectbox(
            "مرجع الأرقام المالية / Financial Reference",
            options=["D04 (التحليل المالي)", "غير محدد (Unresolved)"],
            index=0,
        )
        fin_ref = "D04" if fin_ref_opt.startswith("D04") else None

        st.warning(
            "هذه الحالات بيانات وهمية 100% مخصصة للاختبار والعرض العام فقط (Synthetic Fixtures)."
            if is_ar
            else "These example cases use 100% synthetic fixture data for testing and public demonstration only."
        )

        if st.button("تشغيل المراجعة الآن" if is_ar else "Run Pre-Submission Review", type="primary"):
            report = review_synthetic_case(
                EXAMPLE_CASES[selected_label],
                grok_mode=grok_mode,
                test_mode=True,
                override_metadata={"financial_reference_doc_id": fin_ref},
            )
    else:
        allow_real = is_real_docs_upload_enabled()
        if not allow_real:
            st.error(
                "رفع المستندات الحقيقية مغلق افتراضياً لحماية خصوصية العملاء. لتفعيله، اضبط RIYADAH_ALLOW_REAL_DOCS=true بعد اعتماد سياسة الحفظ والإفصاح عن الإرسال لخدمة Grok، أو استخدم «حالات تجريبية وهمية» من القائمة الجانبية."
                if is_ar
                else "Document upload mode is disabled by default to protect client confidentiality. Set RIYADAH_ALLOW_REAL_DOCS=true after confirming data handling and Grok API disclosure, or use Synthetic Example Cases from the sidebar."
            )
            st.stop()

        applicant_profile = st.sidebar.selectbox(
            "صفة مقدم الطلب / Applicant Profile",
            options=[
                "undetermined",
                "individual_resident_in_ksa",
                "individual_nonresident_in_ksa",
                "corporate_entity",
            ],
        )
        review_track = st.sidebar.selectbox(
            "نوع المعاملة / Review Track",
            options=["new_registration", "amendment", "renewal", "undetermined"],
        )
        fin_ref_up = st.sidebar.selectbox(
            "المرجع المالي المعتمد / Financial Reference",
            options=["D04", "D02", "None"],
        )
        uploaded = st.file_uploader(
            "ارفع مستندات الحزمة (PDF, DOCX, MD, TXT)" if is_ar else "Upload Package Documents (PDF, DOCX, MD, TXT)",
            accept_multiple_files=True,
        )

        if st.button("تحليل الملفات المرفوعة" if is_ar else "Audit Uploaded Package", type="primary"):
            if not uploaded:
                st.error("يرجى رفع ملف واحد على الأقل." if is_ar else "Please upload at least one file.")
            else:
                file_tuples = [(f.name, f.read()) for f in uploaded]
                meta = CaseMetadata(
                    case_id="UPLOAD-01",
                    applicant_profile=applicant_profile,
                    review_track=review_track,
                    financial_reference_doc_id=None if fin_ref_up == "None" else fin_ref_up,
                    synthetic=not allow_real,
                )
                report = review_uploaded_package(
                    file_tuples,
                    meta,
                    grok_mode=grok_mode,
                    test_mode=False,
                )

    if report:
        render_report_ui(report, is_ar=is_ar)


def render_report_ui(report: dict, *, is_ar: bool) -> None:
    rd = report["readiness"]
    score_display = (
        f"{rd['score']:.1f} / 100"
        if rd["score"] is not None
        else ("درجة غير متاحة" if is_ar else "Unavailable")
    )
    crit_count = sum(1 for f in report["findings"] if f["severity"] == "critical")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("درجة الجاهزية" if is_ar else "Readiness Score", score_display)
    c2.metric("تغطية الفحص" if is_ar else "Audit Coverage", f"{rd['coverage']:.1f}%")
    c3.metric("ملاحظات حرجة" if is_ar else "Critical Findings", crit_count)
    c4.metric("محرك Grok" if is_ar else "Grok Engine", report["grok_status"])

    if rd["status"] == "ready":
        st.success(rd["status_ar"] if is_ar else rd["status_en"])
    elif rd["status"] == "needs_completion":
        st.error(rd["status_ar"] if is_ar else rd["status_en"])
    else:
        st.warning(rd["status_ar"] if is_ar else rd["status_en"])

    if report["grok_status"] == "failed":
        st.warning(
            f"تعذّر توليد الملخص عبر Grok API ({report.get('grok_error')}). يظل التقرير الحسابي وجدول الجرد متاحين بالكامل."
            if is_ar
            else f"Grok API summary generation failed ({report.get('grok_error')}). Deterministic arithmetic and inventory results remain available."
        )

    tab1, tab2, tab3, tab4 = st.tabs(
        ["الملاحظات والإصلاحات", "جرد المستندات", "الملخص التنفيذي (AR/EN)", "المصادر والتصدير"]
        if is_ar
        else ["Findings & Fixes", "Document Inventory", "Executive Summary (AR/EN)", "Sources & Export"]
    )

    with tab1:
        if not report["findings"]:
            st.success("لا توجد تعارضات أو نواقص ضمن القواعد المطبّقة." if is_ar else "No findings detected under active rules.")
        for f in report["findings"]:
            scope_badge = (
                "<span class='badge-official'>رسمي / Official</span>"
                if f["scope"] == "official"
                else "<span class='badge-internal'>داخلي / Internal</span>"
            )
            title = f["title_ar"] if is_ar else f["title_en"]
            with st.expander(f"[{f['severity'].upper()}] {title} — `{f['rule_id']}`", expanded=(f["severity"] == "critical")):
                st.markdown(scope_badge, unsafe_allow_html=True)
                st.markdown(f"**{'الموضع' if is_ar else 'Locator'}:** `{f['locator']}`")
                st.markdown(f"**{'القيمة الحالية' if is_ar else 'Current Value'}:** {f['current_value']}")
                if f.get("reference_value"):
                    st.markdown(f"**{'القيمة المرجعية' if is_ar else 'Reference Value'}:** {f['reference_value']}")
                st.markdown(f"**{'التفصيل' if is_ar else 'Details'}:** {f['explanation_ar'] if is_ar else f['explanation_en']}")
                st.markdown(f"**{'خطوة الإصلاح' if is_ar else 'Remediation'}:** {f['remediation_ar'] if is_ar else f['remediation_en']}")

        st.subheader("توزيع المحاور" if is_ar else "Axis Breakdown")
        for _, ax in rd.get("axis_breakdown", {}).items():
            lbl = ax["label_ar"] if is_ar else ax["label_en"]
            sc = ax["score"] if ax["score"] is not None else 0.0
            st.write(f"**{lbl}** ({ax['earned_points']:.1f}/{ax['evaluable_points']:.1f} — {sc:.1f}%)")
            st.progress(min(max(int(sc), 0), 100))

    with tab2:
        st.dataframe(
            [
                {
                    "ID": d["doc_id"],
                    "Document": d["title"],
                    "Status": d["status"],
                    "Applicability": d["applicability"],
                    "Responsible": d["responsible_party"],
                    "Duplicate Of": d["duplicate_of"] or "-",
                    "Notes": "; ".join(d["notes"]),
                }
                for d in report["inventory"]
            ],
            use_container_width=True,
        )

    with tab3:
        col_ar, col_en = st.columns(2)
        with col_ar:
            st.subheader("الملخص التنفيذي (العربية)")
            st.text(report["executive_summary"]["ar"])
        with col_en:
            st.subheader("Executive Summary (English)")
            st.text(report["executive_summary"]["en"])

    with tab4:
        st.markdown(f"**Ruleset Version:** `{report['ruleset_version']}`")
        for src in report.get("official_sources", []):
            st.markdown(f"- [{src['title']}]({src['url']}) — v`{src['version']}` (verified `{src['verified_at']}`)")

        md_ar = render_markdown_report(report, lang="ar")
        md_en = render_markdown_report(report, lang="en")
        json_str = json.dumps(report, ensure_ascii=False, indent=2)

        d1, d2, d3 = st.columns(3)
        d1.download_button(
            "تنزيل التقرير (عربي MD)",
            data=md_ar.encode("utf-8"),
            file_name=f"{report['review_id']}_ar.md",
            mime="text/markdown",
        )
        d2.download_button(
            "Download Report (EN MD)",
            data=md_en.encode("utf-8"),
            file_name=f"{report['review_id']}_en.md",
            mime="text/markdown",
        )
        d3.download_button(
            "Download JSON",
            data=json_str.encode("utf-8"),
            file_name=f"{report['review_id']}.json",
            mime="application/json",
        )


if __name__ == "__main__":
    main()
