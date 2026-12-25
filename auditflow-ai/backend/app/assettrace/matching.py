import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.assettrace.dsa import InvertedIndexBM25, tokenize_with_synonyms
from app.assettrace.fingerprinting import visual_similarity

# Category-dependent base modality weights (sum to 1.0)
CATEGORY_MODALITY_WEIGHTS: dict[str, dict[str, float]] = {
    "electronics": {"visual": 0.20, "text": 0.25, "location": 0.15, "temporal": 0.10, "attribute": 0.30},
    "clothing": {"visual": 0.30, "text": 0.30, "location": 0.15, "temporal": 0.10, "attribute": 0.15},
    "identity_document": {"visual": 0.10, "text": 0.25, "location": 0.20, "temporal": 0.15, "attribute": 0.30},
    "bag": {"visual": 0.30, "text": 0.25, "location": 0.15, "temporal": 0.10, "attribute": 0.20},
    "default": {"visual": 0.22, "text": 0.28, "location": 0.15, "temporal": 0.10, "attribute": 0.25},
}

FIXED_WEIGHTS: dict[str, float] = {
    "visual": 0.20,
    "text": 0.30,
    "location": 0.15,
    "temporal": 0.10,
    "attribute": 0.25,
}


@dataclass
class MatchInputItem:
    id: str
    category: str
    brand: str | None
    model: str | None
    color: str | None
    title: str
    description: str
    location_id: str | None
    timestamp: datetime | None
    time_uncertain: bool = False
    distinguishing_features: str | None = None
    image_embedding: list[float] | None = None
    perceptual_hash: str | None = None


@dataclass
class AMRSResult:
    found_asset_id: str
    amrs_score: float
    visual_score: float | None
    text_score: float | None
    location_score: float | None
    temporal_score: float | None
    attribute_score: float | None
    weights_used: dict[str, float]
    missing_modalities: list[str]
    matching_attributes: list[str]
    conflicting_attributes: list[str]
    explanation: str
    uncertainty_note: str


def _jaccard_tokens(a: str, b: str) -> float:
    ta = set(tokenize_with_synonyms(a))
    tb = set(tokenize_with_synonyms(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _compute_location_score(
    lost_loc_id: str | None,
    found_loc_id: str | None,
    distance_map: dict[tuple[str, str], float] | None = None,
) -> float | None:
    if not lost_loc_id or not found_loc_id:
        return None
    if lost_loc_id == found_loc_id:
        return 1.0
    if distance_map and (lost_loc_id, found_loc_id) in distance_map:
        d = distance_map[(lost_loc_id, found_loc_id)]
        return round(math.exp(-d / 350.0), 4)
    return 0.35


def _compute_temporal_score(
    lost_dt: datetime | None,
    found_dt: datetime | None,
    uncertain: bool = False,
) -> float | None:
    if not lost_dt or not found_dt:
        return None
    delta_hours = (found_dt - lost_dt).total_seconds() / 3600.0
    # Found far before lost is implausible unless date is uncertain
    if delta_hours < -24.0 and not uncertain:
        return 0.05
    abs_hours = abs(delta_hours)
    scale = 168.0 if uncertain else 72.0
    return round(math.exp(-abs_hours / scale), 4)


def _compute_attribute_score(
    lost: MatchInputItem,
    found: MatchInputItem,
) -> tuple[float | None, list[str], list[str]]:
    matching: list[str] = []
    conflicting: list[str] = []
    checks: list[float] = []

    if lost.category and found.category:
        if lost.category.strip().lower() == found.category.strip().lower():
            checks.append(1.0)
            matching.append(f"category:{found.category}")
        else:
            checks.append(0.0)
            conflicting.append(f"category:{lost.category}!={found.category}")

    for attr_name, lv, fv in [
        ("brand", lost.brand, found.brand),
        ("model", lost.model, found.model),
        ("color", lost.color, found.color),
    ]:
        if lv and fv:
            if lv.strip().lower() == fv.strip().lower():
                checks.append(1.0)
                matching.append(f"{attr_name}:{fv}")
            else:
                sim = _jaccard_tokens(lv, fv)
                checks.append(sim)
                if sim >= 0.6:
                    matching.append(f"{attr_name}~={fv}")
                else:
                    conflicting.append(f"{attr_name}:{lv}!={fv}")

    if not checks:
        return None, matching, conflicting
    return round(sum(checks) / len(checks), 4), matching, conflicting


def rank_candidates_amrs(
    lost: MatchInputItem,
    found_items: list[MatchInputItem],
    *,
    adaptive: bool = True,
    normalize_missing: bool = True,
    use_visual: bool = True,
    use_text: bool = True,
    use_location: bool = True,
    use_temporal: bool = True,
    use_attribute: bool = True,
    distance_map: dict[tuple[str, str], float] | None = None,
    top_k: int = 10,
) -> list[AMRSResult]:
    """Rank found asset candidates against a lost report using Adaptive Multimodal Recovery Scoring."""
    if not found_items:
        return []

    bm25 = InvertedIndexBM25()
    for f in found_items:
        doc_text = " ".join(
            p for p in [f.category, f.brand or "", f.model or "", f.color or "", f.title, f.description] if p
        )
        bm25.add_document(f.id, doc_text)

    lost_text = " ".join(
        p
        for p in [
            lost.category,
            lost.brand or "",
            lost.model or "",
            lost.color or "",
            lost.title,
            lost.description,
            lost.distinguishing_features or "",
        ]
        if p
    )
    bm25_scores = bm25.score_query(lost_text)

    cat_key = lost.category.strip().lower()
    base_weights = (
        CATEGORY_MODALITY_WEIGHTS.get(cat_key, CATEGORY_MODALITY_WEIGHTS["default"])
        if adaptive
        else FIXED_WEIGHTS
    )

    results: list[AMRSResult] = []
    for f in found_items:
        vis = (
            visual_similarity(lost.image_embedding, f.image_embedding, lost.perceptual_hash, f.perceptual_hash)
            if use_visual
            else None
        )
        if use_text:
            f_text = f"{f.title} {f.description} {f.brand or ''} {f.model or ''} {f.color or ''}"
            jac = _jaccard_tokens(lost_text, f_text)
            bm = bm25_scores.get(f.id, 0.0)
            txt = round(0.6 * bm + 0.4 * jac, 4)
        else:
            txt = None

        loc = _compute_location_score(lost.location_id, f.location_id, distance_map) if use_location else None
        tmp = (
            _compute_temporal_score(lost.timestamp, f.timestamp, lost.time_uncertain)
            if use_temporal
            else None
        )
        if use_attribute:
            attr, matching_attrs, conflicting_attrs = _compute_attribute_score(lost, f)
        else:
            attr, matching_attrs, conflicting_attrs = None, [], []

        raw_scores: dict[str, float | None] = {
            "visual": vis,
            "text": txt,
            "location": loc,
            "temporal": tmp,
            "attribute": attr,
        }
        missing = [k for k, v in raw_scores.items() if v is None]

        # Adaptive weight renormalization across available modalities
        if normalize_missing:
            avail_weights = {k: base_weights[k] for k, v in raw_scores.items() if v is not None}
            w_sum = sum(avail_weights.values())
            norm_weights = (
                {k: round(w / w_sum, 4) for k, w in avail_weights.items()}
                if w_sum > 0
                else {}
            )
            amrs = sum((raw_scores[k] or 0.0) * w for k, w in norm_weights.items())
        else:
            norm_weights = dict(base_weights)
            amrs = sum((raw_scores[k] or 0.0) * w for k, w in norm_weights.items())

        # Penalize category mismatch when category was explicitly checked
        if any(c.startswith("category:") for c in conflicting_attrs):
            amrs *= 0.35

        amrs = round(max(0.0, min(1.0, amrs)), 4)

        match_str = ", ".join(matching_attrs) if matching_attrs else "no explicit metadata attributes"
        conflict_str = (
            f" Conflicting attributes: {', '.join(conflicting_attrs)}."
            if conflicting_attrs
            else ""
        )
        missing_str = (
            f" Missing modalities ({', '.join(missing)}) were excluded and remaining weights renormalized."
            if missing
            else ""
        )
        explanation = (
            f"Candidate matches {match_str} (AMRS {amrs:.2f}).{conflict_str}{missing_str} "
            "Similarity alone does not establish ownership; independent evidence verification is required."
        )
        uncertainty_note = (
            "Elevated uncertainty due to missing modality evidence or uncertain loss timestamp."
            if (missing or lost.time_uncertain)
            else "All active modalities evaluated; human ownership verification still required."
        )

        results.append(
            AMRSResult(
                found_asset_id=f.id,
                amrs_score=amrs,
                visual_score=vis,
                text_score=txt,
                location_score=loc,
                temporal_score=tmp,
                attribute_score=attr,
                weights_used=norm_weights,
                missing_modalities=missing,
                matching_attributes=matching_attrs,
                conflicting_attributes=conflicting_attrs,
                explanation=explanation,
                uncertainty_note=uncertainty_note,
            )
        )

    results.sort(key=lambda r: r.amrs_score, reverse=True)
    return results[:top_k]


def evaluate_ownership_evidence(evidence_items: list[dict[str, Any]], asset_protected: dict[str, Any]) -> tuple[float, str]:
    """
    Compute independent Ownership Evidence Confidence Score (0..100) and decision tier.
    Does NOT depend on visual/text similarity scores.
    """
    if not evidence_items:
        return 0.0, "insufficient_evidence"

    type_weights = {
        "serial_number": 55.0,
        "proof_of_purchase": 40.0,
        "prior_registration": 40.0,
        "distinguishing_trait": 25.0,
        "supporting_doc": 20.0,
    }
    total = 0.0
    protected_serial = str(asset_protected.get("serial_number", "")).strip().upper()

    for ev in evidence_items:
        etype = str(ev.get("evidence_type", "supporting_doc"))
        base = type_weights.get(etype, 15.0)
        payload = ev.get("protected_payload") or {}
        if etype == "serial_number" and protected_serial:
            submitted_serial = str(payload.get("serial_number", "")).strip().upper()
            if submitted_serial and submitted_serial == protected_serial:
                total += base
            elif submitted_serial:
                total -= 15.0  # Contradictory serial reduces confidence
        else:
            total += base * 0.85

    score = round(max(0.0, min(100.0, total)), 2)
    if score >= 65.0:
        decision = "sufficient_evidence"
    elif score >= 30.0:
        decision = "requires_manual_verification"
    else:
        decision = "insufficient_evidence"
    return score, decision
