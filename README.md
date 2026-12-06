# Riyadah Copilot | مساعد التسجيل للمنشآت الريادية 🇸🇦

[![Built with Grok](https://img.shields.io/badge/Built%20with-Grok%20API%20%26%20Grok%20Build-000000?style=flat-square)](https://x.ai)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/UI-Streamlit%20(RTL%20%2F%20LTR)-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg?style=flat-square)](LICENSE)

> **Preparatory Pre-Submission Review Copilot** for Saudi **Entrepreneurial Establishment Registration** (*التسجيل للمنشآت الريادية*) packages before submitting to the **Ministry of Investment of Saudi Arabia (MISA)** — built for founders, incubators, and accelerators across Saudi Arabia and MENA.

---

## Why Riyadah Copilot? | لماذا هذا المشروع؟

Entrepreneurial registration applications frequently face delays or rejections because of preventable package defects: conflicting legal formation status across documents, mismatched product launch scope between the Pitch Deck and Business Plan, arithmetic errors in financial tables or valuation formulas, missing conditional No-Objection Letters (NOC) for resident applicants, or missing ISIC activity codes.

**Riyadah Copilot** combines:
1. **Deterministic `Decimal` arithmetic & rule auditing** — exact recalculation of percentage fees, unit economics, valuation formulas, and periodic cash tables, with strict rounding-precision rules and zero false positives on valid rounded slides.
2. **Strict Official vs. Internal Scope Separation** — distinguishes official MISA requirements (Support Letter, conditional NOC, activity code) from internal incubator preparation checklists (Business Plan, Feasibility Study, LOI).
3. **xAI Grok API Bilingual Synthesis** — generates consistent Arabic and English executive summaries with matching verified figures, strict prompt-injection isolation (`<UNTRUSTED_CASE_DATA>`), and graceful fallback if the API is unavailable.
4. **Bilingual Arabic (RTL) & English (LTR) Streamlit UI** — upload PDF/DOCX/MD packages or test immediately with 3 synthetic oracle-verified cases.

> **Disclaimer:** Readiness scores are internal preparatory indicators only. Official registration and licensing decisions belong solely to the Ministry of Investment of Saudi Arabia (MISA). All example cases in `examples/` use **100% synthetic data** — never commit real client files or API keys.

---

## Architecture | هيكل المشروع

```text
riyadah-copilot/
├── app/
│   └── streamlit_app.py       # Bilingual (Arabic RTL / English LTR) web interface
├── engine/
│   ├── checklist/             # Versioned official, internal, and test YAML rulesets
│   ├── analyzer/              # Ingestion, normalization, extraction, Decimal audit, Grok client
│   ├── report/                # JSON Schema validation + AR/EN Markdown report renderer
│   └── pipeline.py            # End-to-end review orchestrator
├── examples/                  # 3 synthetic fixture cases (MIX-01, MIX-02, MIX-03)
├── tests/                     # 14+ automated acceptance, edge-case, and security tests
└── docs/                      # Engineering spec, rules history, and Grok Build usage log
```

---

## Quickstart | التشغيل السريع

```bash
# 1. Clone the repository
git clone https://github.com/constghanem/riyadah-copilot.git
cd riyadah-copilot

# 2. Create a virtual environment and install dependencies
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate
pip install -r requirements.txt

# 3. (Optional) Configure xAI Grok API key for live executive summaries
cp .env.example .env
# Edit .env and set XAI_API_KEY=your_key_here (leave blank to run offline mock mode)

# 4. Run the test suite (works offline without an API key)
pytest -v

# 5. Launch the bilingual Streamlit app
streamlit run app/streamlit_app.py
```

---

## Synthetic Test Cases | الحالات التجريبية الوهمية

Every example file in `examples/` contains synthetic names, numbers, and identifiers. The engine strictly strips everything after `## TEST-ORACLE` before ingestion.

| Case | Scenario | Verified Detections |
|---|---|---|
| `01-Madar-Workbench.md` | Complete on paper, hidden conflicts | `ENTITY_STATUS_MISMATCH`, `PRODUCT_SCOPE_MISMATCH`, `FORMULA_MISMATCH` (56,970 vs 51,200), `VALUATION_MISMATCH` (3,033,000 vs 3,220,000); accepts valid `1.90M`/`0.19M` rounding |
| `02-Mirbat-Learning.md` | Missing attachments & math defects | `MIN_CASH_MISMATCH` (460,000 quarterly), `UNIT_COST_MISMATCH` (489,600 vs 518,000), `TEAM_DETAILS_MISSING`, `ACTIVITY_CODE_MISSING`, `MISSING_CONDITIONAL_NOC`, `MISSING_SUPPORT`, `INTERNAL_LOI_GAP` |
| `03-Nasab-Resource.md` | Consistent package (non-resident) | Zero findings, `D07` marked `not_applicable` without penalizing score (`100.0/100`), accepts `0.46M` rounding |

---

## Official Reference Sources (Verified 2026-12-06) | المصادر الرسمية

- [MISA Investor Guide (Arabic) — التسجيل للمنشآت الريادية](https://investsaudi.sa/documents/investor-guide/Investor-Guide_13-01-ar.pdf#page=55) (`13-01-ar`)
- [MISA Investor Guide (English) — Section 5.1.2](https://misa.gov.sa/app/uploads/2026/06/Investor-Guide_13-02_en.pdf#page=55) (`13-02-en`)
- [MISA Frequently Asked Questions](https://misa.gov.sa/frequently-asked-questions/)

---

## Security & Privacy | الأمان والخصوصية

- **Zero hardcoded secrets:** API keys are read strictly from environment variables (`.env` is gitignored).
- **Prompt-injection isolation:** Uploaded document text is treated strictly as passive data inside `<UNTRUSTED_CASE_DATA>` in a `user`-role message with zero tool-calling access; deterministic Python `Decimal` rules cannot be overridden by document text.
- **Real-document gate:** Uploading real client documents requires explicit opt-in via `RIYADAH_ALLOW_REAL_DOCS=true` after confirming data handling and Grok API disclosure.

---

## Built with Grok

- Runtime executive summary synthesis uses the **xAI Grok API** (`engine/analyzer/grok_client.py`) with configurable `XAI_MODEL`.
- Final code review, security hardening, and polish were executed using **Grok Build** (`grok-4.7`). See [`docs/GROK_BUILD_LOG.md`](docs/GROK_BUILD_LOG.md) for the recorded session evidence.

## License

Released under the [MIT License](LICENSE).
