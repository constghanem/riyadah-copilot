"""JSON Schema for Riyadah Copilot review output (SPEC Section 3.6)."""

from __future__ import annotations

from typing import Any

import jsonschema

REPORT_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "review_id",
        "ruleset_version",
        "inventory",
        "findings",
        "readiness",
        "executive_summary",
    ],
    "properties": {
        "review_id": {"type": "string", "minLength": 1},
        "ruleset_version": {"type": "string", "minLength": 1},
        "generated_at": {"type": "string"},
        "synthetic": {"type": "boolean"},
        "metadata": {"type": "object"},
        "official_sources": {"type": "array"},
        "grok_status": {"type": "string", "enum": ["live", "mock", "failed"]},
        "grok_model": {"type": "string"},
        "grok_error": {"type": ["string", "null"]},
        "inventory": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["doc_id", "doc_type", "status", "applicability", "responsible_party"],
                "properties": {
                    "doc_id": {"type": "string"},
                    "doc_type": {"type": "string"},
                    "title": {"type": "string"},
                    "filename": {"type": "string"},
                    "file_format": {"type": "string"},
                    "status": {
                        "type": "string",
                        "enum": ["present", "missing", "unreadable", "not_applicable", "undetermined", "unsupported"],
                    },
                    "applicability": {
                        "type": "string",
                        "enum": ["applicable", "not_applicable", "undetermined"],
                    },
                    "responsible_party": {"type": "string"},
                    "content_hash": {"type": "string"},
                    "duplicate_of": {"type": ["string", "null"]},
                    "notes": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["rule_id", "severity", "scope", "locator", "current_value"],
                "properties": {
                    "rule_id": {"type": "string"},
                    "severity": {"type": "string", "enum": ["critical", "important", "improvement"]},
                    "scope": {"type": "string", "enum": ["official", "internal"]},
                    "axis": {"type": "string"},
                    "title_ar": {"type": "string"},
                    "title_en": {"type": "string"},
                    "locator": {"type": "string"},
                    "current_value": {"type": "string"},
                    "reference_value": {"type": ["string", "null"]},
                    "explanation_ar": {"type": "string"},
                    "explanation_en": {"type": "string"},
                    "remediation_ar": {"type": "string"},
                    "remediation_en": {"type": "string"},
                    "needs_user_resolution": {"type": "boolean"},
                },
            },
        },
        "readiness": {
            "type": "object",
            "required": ["score", "coverage", "status"],
            "properties": {
                "score": {"type": ["number", "null"]},
                "coverage": {"type": "number"},
                "status": {"type": "string", "enum": ["ready", "needs_completion", "unavailable"]},
                "status_ar": {"type": "string"},
                "status_en": {"type": "string"},
                "critical_pending": {"type": "boolean"},
                "official_unresolved": {"type": "boolean"},
                "axis_breakdown": {"type": "object"},
            },
        },
        "executive_summary": {
            "type": "object",
            "required": ["ar", "en"],
            "properties": {
                "ar": {"type": "string", "minLength": 1},
                "en": {"type": "string", "minLength": 1},
            },
        },
    },
}


def validate_report(report: dict[str, Any]) -> None:
    """Validate a generated review report against the minimum SPEC JSON schema."""
    jsonschema.validate(instance=report, schema=REPORT_JSON_SCHEMA)
