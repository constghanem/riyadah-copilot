# Changelog

All notable changes to **Riyadah Copilot** are documented in this file.

## [0.1.0] - 2026-12-06
### Added
- Versioned YAML rulesets separating official MISA Entrepreneurial Registration requirements (`official_rules.yaml`), internal incubator preparation rules (`internal_rules.yaml`), and synthetic test extensions (`test_rules.yaml`).
- Multi-format package ingestion (`PDF`, `DOCX`, `MD`, `TXT`) with SHA-256 duplicate detection, unsupported-format reporting, unreadable-document flagging, and strict `## TEST-ORACLE` stripping.
- Deterministic `Decimal` arithmetic auditor covering percentage fees, unit economics, valuation formulas, periodic cash tables, and precision-aware rounding checks.
- Weighted 5-axis readiness score (25/25/25/15/10) and independent audit coverage calculation with `needs_completion` gating on critical or unresolved official rules.
- xAI Grok API integration (`engine/analyzer/grok_client.py`) with prompt-injection isolation, JSON schema validation, offline deterministic mock mode, and graceful degradation on API errors.
- Bilingual Arabic (RTL) and English (LTR) Streamlit web interface with JSON and AR/EN Markdown report exports.
- Automated `pytest` suite covering all 3 synthetic oracle cases and edge/security scenarios, plus GitHub Actions CI workflow.
