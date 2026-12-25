"""Idempotent seed script for AssetTrace 2.0 demo data inside AuditFlow Demo Workspace."""
from datetime import UTC, datetime, timedelta
import hashlib
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.assettrace.benchmarks import execute_full_benchmark_suite  # noqa: E402
from app.assettrace.custody import append_custody_event  # noqa: E402
from app.assettrace.dsa import ClaimScheduleItem, compute_dynamic_priority  # noqa: E402
from app.assettrace.fingerprinting import compute_asset_fingerprint  # noqa: E402
from app.assettrace.matching import (  # noqa: E402
    MatchInputItem,
    evaluate_ownership_evidence,
    rank_candidates_amrs,
)
from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.assettrace import (  # noqa: E402
    AssetBenchmarkRun,
    AssetLocation,
    AssetLocationEdge,
    AssetStatus,
    ClaimStatus,
    FoundAsset,
    LostReport,
    MatchCandidate,
    OwnershipClaim,
    OwnershipEvidence,
)
from app.models.auth import Organization, User  # noqa: E402

DEMO_ORG_SLUG = "auditflow-demo-workspace"


def seed_assettrace_demo() -> None:
    db = SessionLocal()
    try:
        org = db.query(Organization).filter(Organization.slug == DEMO_ORG_SLUG).first()
        if not org:
            print("Run scripts/seed_demo.py first to create the demo workspace.")
            return

        if db.query(FoundAsset).filter(FoundAsset.organization_id == org.id).count() > 0:
            print("AssetTrace demo data already exists in demo workspace.")
            return

        admin = db.query(User).filter(User.email == "demo@auditflow-demo.com").first()
        reviewer = db.query(User).filter(User.email == "reviewer@auditflow-demo.com").first()
        operator = db.query(User).filter(User.email == "operator@auditflow-demo.com").first()
        actor_id = (operator or admin).id

        # 1. Campus Custody Network Graph
        loc_specs = [
            ("LIB-DESK", "Central Library Desk", "reception", "07:00-23:00", True, True, True),
            ("MAIN-HALL", "Main Corridor Hall", "corridor", "06:00-22:00", True, True, True),
            ("NORTH-ANNEX", "North Academic Annex", "department_office", "08:00-19:00", True, True, True),
            ("ENG-LAB", "Engineering Lab Wing", "laboratory", "08:00-20:00", True, True, True),
            ("SEC-VAULT", "Central Security Vault", "storage_room", "24x7", True, True, True),
        ]
        locs: dict[str, AssetLocation] = {}
        for code, name, ltype, hrs, acc, act, staff in loc_specs:
            loc = AssetLocation(
                organization_id=org.id,
                code=code,
                name=name,
                location_type=ltype,
                operating_hours=hrs,
                is_accessible=acc,
                is_active=act,
                staff_available=staff,
            )
            db.add(loc)
            db.flush()
            locs[code] = loc

        edges = [
            ("LIB-DESK", "MAIN-HALL", 60.0, 1.5, True, False),   # Closed corridor demo!
            ("MAIN-HALL", "SEC-VAULT", 55.0, 1.5, True, True),
            ("LIB-DESK", "NORTH-ANNEX", 110.0, 2.5, True, True),
            ("NORTH-ANNEX", "SEC-VAULT", 95.0, 2.0, True, True),
            ("ENG-LAB", "NORTH-ANNEX", 85.0, 2.0, True, True),
            ("ENG-LAB", "SEC-VAULT", 140.0, 3.0, False, True),   # Non-accessible shortcut
        ]
        for u, v, dist_m, mins, acc, is_open in edges:
            db.add(
                AssetLocationEdge(
                    organization_id=org.id,
                    from_location_id=locs[u].id,
                    to_location_id=locs[v].id,
                    distance_meters=dist_m,
                    estimated_minutes=mins,
                    is_accessible=acc,
                    is_open=is_open,
                )
            )

        # 2. Found Assets (including near-identical black laptops for disambiguation demo)
        now = datetime.now(UTC)
        secret = get_settings().SECRET_KEY
        asset_specs = [
            (
                "AST-LAP-001",
                "electronics",
                "Dell",
                "XPS 13",
                "Black",
                "Black Dell XPS 13 Laptop",
                "Black matte Dell XPS 13 laptop with a small blue robotics club sticker on lid.",
                "LIB-DESK",
                "SEC-VAULT",
                "critical",
                "SN-DELL-XPS-8842",
                now - timedelta(hours=3),
            ),
            (
                "AST-LAP-002",
                "electronics",
                "Dell",
                "Latitude 5430",
                "Black",
                "Black Dell Latitude Laptop",
                "Black Dell business laptop found near Engineering Lab charging bench.",
                "ENG-LAB",
                "SEC-VAULT",
                "high",
                "SN-DELL-LAT-3310",
                now - timedelta(hours=18),
            ),
            (
                "AST-BAG-003",
                "bag",
                "NorthFace",
                "Borealis",
                "Navy",
                "Navy NorthFace Backpack",
                "Navy backpack containing notebook and USB-C hub.",
                "NORTH-ANNEX",
                "NORTH-ANNEX",
                "medium",
                "",
                now - timedelta(hours=9),
            ),
            (
                "AST-ID-004",
                "identity_document",
                "Campus",
                "Student Smart ID",
                "White",
                "University Student Smart ID Card",
                "Laminated campus access ID card found near Main Corridor Hall.",
                "MAIN-HALL",
                "SEC-VAULT",
                "high",
                "ID-2026-4491",
                now - timedelta(hours=5),
            ),
        ]

        created_assets: list[FoundAsset] = []
        for tag, cat, brand, model, color, title, desc, f_loc, c_loc, crit, serial, found_ts in asset_specs:
            protected = {"serial_number": serial} if serial else {}
            fp = compute_asset_fingerprint(
                secret,
                category=cat,
                brand=brand,
                model=model,
                color=color,
                serial_number=serial or None,
                perceptual_hash=None,
            )
            a = FoundAsset(
                organization_id=org.id,
                asset_tag=tag,
                category=cat,
                brand=brand,
                model=model,
                color=color,
                title=title,
                description=desc,
                found_at=found_ts,
                found_location_id=locs[f_loc].id,
                current_location_id=locs[c_loc].id,
                registered_by_id=actor_id,
                criticality=crit,
                status=AssetStatus.IN_CUSTODY.value,
                protected_attributes=protected,
                fingerprint_hash=fp,
            )
            db.add(a)
            db.flush()
            append_custody_event(
                db,
                organization_id=org.id,
                asset_id=a.id,
                event_type="ASSET_REGISTERED",
                actor_user_id=actor_id,
                previous_status=AssetStatus.FOUND.value,
                new_status=AssetStatus.IN_CUSTODY.value,
                previous_location_id=locs[f_loc].id,
                new_location_id=locs[c_loc].id,
                notes=f"Initial campus intake at {locs[f_loc].name} -> {locs[c_loc].name}",
            )
            created_assets.append(a)

        # 3. Lost Reports + AMRS Matching
        lr1 = LostReport(
            organization_id=org.id,
            reporter_user_id=(admin or operator).id,
            report_code="LR-2026-001",
            category="electronics",
            brand="Dell",
            model="XPS 13",
            color="Black",
            title="Black Dell notebook lost near Central Library",
            description="Lost my black Dell XPS 13 notebook with a blue robotics club sticker on the top cover.",
            lost_date=now - timedelta(hours=5),
            last_known_location_id=locs["LIB-DESK"].id,
            distinguishing_features="Blue robotics club sticker on lid",
            status="OPEN",
        )
        lr2 = LostReport(
            organization_id=org.id,
            reporter_user_id=(operator or admin).id,
            report_code="LR-2026-002",
            category="bag",
            brand="NorthFace",
            model=None,
            color="Navy",
            title="Navy backpack misplaced in North Annex",
            description="Navy backpack with notebook and USB-C charger.",
            lost_date=now - timedelta(hours=12),
            lost_time_uncertain=True,
            last_known_location_id=locs["NORTH-ANNEX"].id,
            status="OPEN",
        )
        db.add(lr1)
        db.add(lr2)
        db.flush()

        found_inputs = [
            MatchInputItem(
                id=a.id,
                category=a.category,
                brand=a.brand,
                model=a.model,
                color=a.color,
                title=a.title,
                description=a.description,
                location_id=a.found_location_id,
                timestamp=a.found_at,
            )
            for a in created_assets
        ]
        ranked = rank_candidates_amrs(
            MatchInputItem(
                id=lr1.id,
                category=lr1.category,
                brand=lr1.brand,
                model=lr1.model,
                color=lr1.color,
                title=lr1.title,
                description=lr1.description,
                location_id=lr1.last_known_location_id,
                timestamp=lr1.lost_date,
                distinguishing_features=lr1.distinguishing_features,
            ),
            found_inputs,
            adaptive=True,
            normalize_missing=True,
        )
        for r in ranked:
            db.add(
                MatchCandidate(
                    organization_id=org.id,
                    lost_report_id=lr1.id,
                    found_asset_id=r.found_asset_id,
                    amrs_score=r.amrs_score,
                    visual_score=r.visual_score,
                    text_score=r.text_score,
                    location_score=r.location_score,
                    temporal_score=r.temporal_score,
                    attribute_score=r.attribute_score,
                    weights_used=r.weights_used,
                    missing_modalities=r.missing_modalities,
                    matching_attributes=r.matching_attributes,
                    conflicting_attributes=r.conflicting_attributes,
                    explanation=r.explanation,
                    uncertainty_note=r.uncertainty_note,
                )
            )

        # 4. Ownership Claims (one strong verified-ready claim, one ambiguous claim held for review)
        ev1 = [
            {
                "evidence_type": "serial_number",
                "summary": "Original Dell purchase invoice serial SN-DELL-XPS-8842",
                "protected_payload": {"serial_number": "SN-DELL-XPS-8842"},
            }
        ]
        s1, d1 = evaluate_ownership_evidence(ev1, created_assets[0].protected_attributes)
        p1, t1 = compute_dynamic_priority(ClaimScheduleItem("c1", "critical", 3.0, s1 / 100.0))
        clm1 = OwnershipClaim(
            organization_id=org.id,
            found_asset_id=created_assets[0].id,
            lost_report_id=lr1.id,
            claimant_user_id=(admin or operator).id,
            status=ClaimStatus.UNDER_REVIEW.value,
            evidence_confidence_score=s1,
            evidence_decision=d1,
            priority_score=p1,
            priority_tier=t1,
            submitted_at=now - timedelta(hours=3),
        )
        db.add(clm1)
        db.flush()
        db.add(
            OwnershipEvidence(
                organization_id=org.id,
                claim_id=clm1.id,
                evidence_type="serial_number",
                summary=ev1[0]["summary"],
                protected_payload=ev1[0]["protected_payload"],
                sha256_hash=hashlib.sha256(json.dumps(ev1[0]["protected_payload"]).encode()).hexdigest(),
                consistency_score=s1,
            )
        )

        # Ambiguous claim on AST-LAP-002 (missing serial -> held for manual verification)
        ev2 = [
            {
                "evidence_type": "distinguishing_trait",
                "summary": "Claims it is a black Dell laptop without serial or receipt",
                "protected_payload": {},
            }
        ]
        s2, d2 = evaluate_ownership_evidence(ev2, created_assets[1].protected_attributes)
        p2, t2 = compute_dynamic_priority(ClaimScheduleItem("c2", "high", 14.0, s2 / 100.0))
        clm2 = OwnershipClaim(
            organization_id=org.id,
            found_asset_id=created_assets[1].id,
            claimant_user_id=(reviewer or admin).id,
            status=ClaimStatus.EVIDENCE_REQUIRED.value,
            evidence_confidence_score=s2,
            evidence_decision=d2,
            priority_score=p2,
            priority_tier=t2,
            submitted_at=now - timedelta(hours=14),
            review_reason="Insufficient independent ownership evidence; requested serial number or proof of purchase.",
        )
        db.add(clm2)
        db.flush()
        db.add(
            OwnershipEvidence(
                organization_id=org.id,
                claim_id=clm2.id,
                evidence_type="distinguishing_trait",
                summary=ev2[0]["summary"],
                protected_payload={},
                sha256_hash=hashlib.sha256(b"{}").hexdigest(),
                consistency_score=s2,
            )
        )

        # 5. Seed initial reproducible benchmark run
        db.add(
            AssetBenchmarkRun(
                organization_id=org.id,
                suite_name="AssetTrace 2.0 Comprehensive Benchmark & Ablation",
                dataset_size=80,
                random_seed=42,
                results_payload=execute_full_benchmark_suite(seed=42),
            )
        )
        db.commit()
        print("Seeded AssetTrace 2.0 campus demo scenario in 'auditflow-demo-workspace'!")
    finally:
        db.close()


if __name__ == "__main__":
    seed_assettrace_demo()
