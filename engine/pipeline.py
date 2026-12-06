"""End-to-end review pipeline orchestrator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from engine.analyzer.auditor import audit_package
from engine.analyzer.extractor import extract_facts
from engine.analyzer.grok_client import generate_executive_summary
from engine.analyzer.ingestion import ingest_synthetic_markdown, ingest_uploaded_files
from engine.analyzer.models import CaseMetadata
from engine.checklist import load_rulesets
from engine.report import build_report_dict


def review_synthetic_case(
    path: Path | str,
    *,
    grok_mode: str = "mock",
    test_mode: bool = True,
    override_metadata: dict[str, Any] | None = None,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Run the full review pipeline on a synthetic Markdown case file."""
    metadata, docs = ingest_synthetic_markdown(path, override_metadata=override_metadata)
    ruleset = load_rulesets(test_mode=test_mode)
    facts = extract_facts(docs)
    findings, _, readiness = audit_package(metadata, docs, facts, ruleset)
    grok_res = generate_executive_summary(
        metadata, docs, facts, findings, readiness, mode=grok_mode, http_client=http_client
    )
    return build_report_dict(metadata, docs, findings, readiness, grok_res, ruleset)


def review_uploaded_package(
    files: list[tuple[str, bytes]],
    metadata: CaseMetadata,
    *,
    grok_mode: str = "auto",
    test_mode: bool = False,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Run the full review pipeline on uploaded PDF/DOCX/MD/TXT files."""
    resolved_meta, docs = ingest_uploaded_files(files, metadata)
    ruleset = load_rulesets(test_mode=test_mode)
    facts = extract_facts(docs)
    findings, _, readiness = audit_package(resolved_meta, docs, facts, ruleset)
    grok_res = generate_executive_summary(
        resolved_meta, docs, facts, findings, readiness, mode=grok_mode, http_client=http_client
    )
    return build_report_dict(resolved_meta, docs, findings, readiness, grok_res, ruleset)
