"""Checklist & ruleset loader with strict separation of official, internal, and test rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

CHECKLIST_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class RuleDefinition:
    rule_id: str
    title_ar: str
    title_en: str
    scope: str  # "official" | "internal"
    axis: str
    weight: int
    condition: str
    required_evidence: str
    severity: str  # "critical" | "important" | "improvement"
    source_url: str
    source_section: str
    source_version: str
    verified_at: str


@dataclass(frozen=True)
class RulesetBundle:
    ruleset_version: str
    verified_at: str
    official_sources: list[dict[str, Any]]
    axes: dict[str, dict[str, Any]]
    rules: list[RuleDefinition]
    rules_by_id: dict[str, RuleDefinition]
    allow_synthetic_codes: bool = False
    allowed_synthetic_codes: set[str] = field(default_factory=set)

    def validate_weights(self) -> None:
        axis_totals: dict[str, int] = {axis: 0 for axis in self.axes}
        for rule in self.rules:
            if rule.axis not in axis_totals:
                raise ValueError(f"Unknown axis '{rule.axis}' on rule '{rule.rule_id}'")
            axis_totals[rule.axis] += rule.weight
        for axis, meta in self.axes.items():
            expected = int(meta["max_points"])
            if axis_totals[axis] != expected:
                raise ValueError(
                    f"Axis '{axis}' weights sum to {axis_totals[axis]}, expected {expected}"
                )


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML structure in {path}")
    return data


def load_rulesets(*, test_mode: bool = False) -> RulesetBundle:
    """Load official and internal rulesets; only load synthetic FIX-* codes in test_mode."""
    official_raw = _load_yaml(CHECKLIST_DIR / "official_rules.yaml")
    internal_raw = _load_yaml(CHECKLIST_DIR / "internal_rules.yaml")

    rules: list[RuleDefinition] = []
    for raw_rule in official_raw.get("rules", []) + internal_raw.get("rules", []):
        rules.append(
            RuleDefinition(
                rule_id=str(raw_rule["rule_id"]),
                title_ar=str(raw_rule["title_ar"]),
                title_en=str(raw_rule["title_en"]),
                scope=str(raw_rule["scope"]),
                axis=str(raw_rule["axis"]),
                weight=int(raw_rule["weight"]),
                condition=str(raw_rule["condition"]),
                required_evidence=str(raw_rule["required_evidence"]),
                severity=str(raw_rule["severity"]),
                source_url=str(raw_rule["source_url"]),
                source_section=str(raw_rule["source_section"]),
                source_version=str(raw_rule["source_version"]),
                verified_at=str(raw_rule["verified_at"]),
            )
        )

    allowed_codes: set[str] = set()
    version_parts = [
        str(official_raw["ruleset_version"]),
        str(internal_raw["ruleset_version"]),
    ]
    if test_mode:
        test_raw = _load_yaml(CHECKLIST_DIR / "test_rules.yaml")
        version_parts.append(str(test_raw["ruleset_version"]))
        for entry in test_raw.get("allowed_synthetic_activity_codes", []):
            allowed_codes.add(str(entry["code"]).strip())

    bundle = RulesetBundle(
        ruleset_version="+".join(version_parts),
        verified_at=str(official_raw["verified_at"]),
        official_sources=list(official_raw.get("sources", [])),
        axes=dict(internal_raw.get("axes", {})),
        rules=rules,
        rules_by_id={r.rule_id: r for r in rules},
        allow_synthetic_codes=test_mode,
        allowed_synthetic_codes=allowed_codes,
    )
    bundle.validate_weights()
    return bundle
