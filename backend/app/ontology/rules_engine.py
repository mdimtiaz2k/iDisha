from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger(__name__)

RULES_FILE = Path(__file__).parent / "career_ontology_rules.json"


@dataclass
class RuleFiring:
    rule_id: str
    rule_name: str
    description: str
    consequence: str
    priority: int
    is_hard_gate: bool
    warning: str = ""
    recommendation: str = ""


@dataclass
class RuleEngineResult:
    cluster: str
    fired_rules: list[RuleFiring]
    hard_gate_violations: list[RuleFiring]
    score_modifier: float
    rule_trace_text: str
    is_eligible: bool


class RulesEngine:
    def __init__(self) -> None:
        self._rules: list[dict] = []
        self._load_rules()

    def _load_rules(self) -> None:
        if RULES_FILE.exists():
            self._rules = json.loads(RULES_FILE.read_text(encoding="utf-8"))
            logger.info("ontology_rules_loaded", count=len(self._rules))
        else:
            logger.warning("ontology_rules_file_missing", path=str(RULES_FILE))

    def fire_rules(
        self,
        cluster: str,
        student_profile: dict,
    ) -> RuleEngineResult:
        fired: list[RuleFiring] = []
        violations: list[RuleFiring] = []
        score_mod = 0.0

        stream = student_profile.get("stream") or "undecided"
        ses_level = student_profile.get("ses_level") or "medium"
        location = student_profile.get("location_type") or "semi_urban"
        academic = student_profile.get("academic_scores", {})
        math_score = academic.get("math", 0)
        bio_score = academic.get("biology", 0)

        for rule in self._rules:
            if not self._rule_applies(rule, cluster, stream, ses_level, location, math_score, bio_score):
                continue

            firing = RuleFiring(
                rule_id=rule["rule_id"],
                rule_name=rule["name"],
                description=rule["description"],
                consequence=rule["consequence"],
                priority=rule.get("priority", 5),
                is_hard_gate=rule.get("hard_gate", False),
                warning=rule.get("warning", ""),
                recommendation=rule.get("recommendation", ""),
            )
            fired.append(firing)

            if rule.get("hard_gate") and not self._passes_hard_gate(rule, cluster, stream, bio_score, math_score):
                violations.append(firing)
                score_mod -= 0.3
            elif "recommendation" in rule and rule["recommendation"]:
                score_mod += 0.05

        is_eligible = len(violations) == 0
        trace_text = self._build_trace_text(cluster, fired, violations)

        return RuleEngineResult(
            cluster=cluster,
            fired_rules=fired,
            hard_gate_violations=violations,
            score_modifier=score_mod,
            rule_trace_text=trace_text,
            is_eligible=is_eligible,
        )

    def generate_rule_trace(self, cluster: str, result: RuleEngineResult) -> dict:
        return {
            "cluster": cluster,
            "rules_checked": len(result.fired_rules),
            "violations": [
                {"rule": v.rule_id, "name": v.rule_name, "consequence": v.consequence}
                for v in result.hard_gate_violations
            ],
            "positive_rules": [
                {"rule": r.rule_id, "name": r.rule_name}
                for r in result.fired_rules
                if r not in result.hard_gate_violations
            ],
            "is_eligible": result.is_eligible,
            "score_modifier": round(result.score_modifier, 3),
            "trace_text": result.rule_trace_text,
        }

    def _rule_applies(
        self,
        rule: dict,
        cluster: str,
        stream: str,
        ses_level: str,
        location: str,
        math_score: float,
        bio_score: float,
    ) -> bool:
        cond = rule.get("condition", {})

        if "cluster" in cond and cond["cluster"] != cluster:
            return False
        if "clusters" in cond and cluster not in cond["clusters"]:
            return False

        if "stream" in cond:
            expected = cond["stream"]
            if isinstance(expected, list) and stream not in expected:
                return False
            if isinstance(expected, str) and stream != expected:
                return False

        if "ses_level" in cond:
            expected = cond["ses_level"]
            if isinstance(expected, list) and ses_level not in expected:
                return False
            if isinstance(expected, str) and ses_level != expected:
                return False

        if "location_type" in cond:
            if location != cond["location_type"]:
                return False

        return True

    def _passes_hard_gate(
        self,
        rule: dict,
        cluster: str,
        stream: str,
        bio_score: float,
        math_score: float,
    ) -> bool:
        rule_id = rule.get("rule_id", "")

        if rule_id == "R003":
            return stream == "science_pcb"
        if rule_id == "R004":
            return stream == "science_pcm"
        if rule_id == "R001":
            return stream == "science_pcb" and bio_score >= 50

        return True

    def _build_trace_text(
        self,
        cluster: str,
        fired: list[RuleFiring],
        violations: list[RuleFiring],
    ) -> str:
        if not fired:
            return f"No specific rules fired for {cluster}."

        lines: list[str] = [f"Ontology rules for {cluster}:"]
        for rule in sorted(fired, key=lambda r: r.priority, reverse=True):
            prefix = "⚠ GATE VIOLATION" if rule in violations else "✓"
            lines.append(f"  {prefix} [{rule.rule_id}] {rule.rule_name}: {rule.consequence}")
            if rule.warning:
                lines.append(f"    Note: {rule.warning}")
            if rule.recommendation:
                lines.append(f"    Tip: {rule.recommendation}")

        return "\n".join(lines)
