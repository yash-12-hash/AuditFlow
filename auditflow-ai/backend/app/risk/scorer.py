from dataclasses import dataclass
from typing import Any

from app.models.verification import RuleStatus
from app.rules.engine import RuleExecutionOutput

SEVERITY_PENALTIES: dict[str, float] = {
    "critical": 30.0,
    "high": 20.0,
    "medium": 10.0,
    "low": 5.0,
    "informational": 0.0,
}

REVIEW_STATUS_PENALTY = 8.0


@dataclass
class RiskAssessment:
    internal_review_score: float | None  # 0 to 100 (higher = higher internal review priority/risk)
    overall_result: str
    insufficient_evidence: bool
    formula_version: str
    explanation: dict[str, Any]


def calculate_risk_score(rule_outputs: list[RuleExecutionOutput]) -> RiskAssessment:
    """
    Transparent, reproducible internal review priority score (0-100).
    NOT an official customs risk rating; a low score does NOT guarantee legal compliance.
    """
    applicable = [r for r in rule_outputs if r.status != RuleStatus.NOT_APPLICABLE]
    if not applicable:
        return RiskAssessment(
            internal_review_score=None,
            overall_result="REVIEW",
            insufficient_evidence=True,
            formula_version="v1.0",
            explanation={
                "note": "Insufficient evidence: no rules were applicable.",
                "disclaimer": "Internal review score only; not an official customs risk rating.",
            },
        )

    total_penalty = 0.0
    breakdown: list[dict[str, Any]] = []
    has_fail = False
    has_review = False

    for ro in applicable:
        if ro.status == RuleStatus.FAIL:
            has_fail = True
            pen = SEVERITY_PENALTIES.get(ro.rule.severity, 15.0)
            total_penalty += pen
            breakdown.append({"rule": ro.rule.code, "status": ro.status.value, "points": pen})
        elif ro.status in {RuleStatus.REVIEW, RuleStatus.ERROR}:
            has_review = True
            total_penalty += REVIEW_STATUS_PENALTY
            breakdown.append(
                {"rule": ro.rule.code, "status": ro.status.value, "points": REVIEW_STATUS_PENALTY}
            )

    score = min(100.0, round(total_penalty, 2))
    overall = "FAIL" if has_fail else ("REVIEW" if has_review else "PASS")
    insufficient = all(
        r.status in {RuleStatus.REVIEW, RuleStatus.NOT_APPLICABLE} for r in rule_outputs
    )

    return RiskAssessment(
        internal_review_score=score,
        overall_result=overall,
        insufficient_evidence=insufficient,
        formula_version="v1.0",
        explanation={
            "formula": "min(100, sum(FAIL_severity_weight + REVIEW_penalty))",
            "weights": SEVERITY_PENALTIES,
            "review_penalty": REVIEW_STATUS_PENALTY,
            "breakdown": breakdown,
            "disclaimer": "Internal review priority score only. Does not represent official customs risk or certify legal compliance.",
        },
    )
