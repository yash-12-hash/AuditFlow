from datetime import UTC, datetime, timedelta
from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageDraw

from app.assettrace.custody import (
    compute_canonical_event_hash,
    sign_checkpoint,
    verify_custody_chain,
)
from app.assettrace.dsa import (
    AssetHashMap,
    ClaimScheduleItem,
    CustodyGraph,
    DynamicClaimMinHeap,
    GraphEdge,
    GraphNode,
    InvertedIndexBM25,
    PrefixTrie,
)
from app.assettrace.fingerprinting import (
    compute_asset_fingerprint,
    compute_image_features,
    generate_qr_svg,
    visual_similarity,
)
from app.assettrace.matching import MatchInputItem, rank_candidates_amrs
from app.models.assettrace import CustodyCheckpoint, CustodyEvent


def _make_png_bytes(color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (96, 96), color=color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([16, 16, 72, 72], fill=(255 - color[0], color[1], 40))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_dsa_structures_and_routing():
    # HashMap resize & lookup
    hm = AssetHashMap(initial_capacity=16)
    for i in range(40):
        hm.put(f"AST-{i:03d}", i)
    assert hm.get("AST-025") == 25
    assert hm.get("MISSING") is None
    assert hm.stats()["capacity"] >= 64

    # PrefixTrie
    trie = PrefixTrie()
    trie.insert("AST-LAP-001", {"id": "1", "asset_tag": "AST-LAP-001"})
    trie.insert("AST-LAP-002", {"id": "2", "asset_tag": "AST-LAP-002"})
    trie.insert("AST-BAG-001", {"id": "3", "asset_tag": "AST-BAG-001"})
    assert len(trie.search_prefix("AST-LAP")) == 2

    # BM25 with synonym expansion ("notebook" -> "laptop")
    bm25 = InvertedIndexBM25()
    bm25.add_document("doc1", "Black Dell XPS 13 Laptop with sticker")
    bm25.add_document("doc2", "Blue Nike Backpack")
    scores = bm25.score_query("black notebook")
    assert scores.get("doc1", 0.0) > scores.get("doc2", 0.0)

    # Dynamic Min-Heap with aging and lazy invalidation
    heap = DynamicClaimMinHeap()
    low_old = ClaimScheduleItem("c-low-old", "low", waiting_hours=55.0, evidence_readiness=0.9, submitted_seq=1)
    crit_new = ClaimScheduleItem("c-crit", "critical", waiting_hours=2.0, evidence_readiness=0.8, submitted_seq=2)
    low_fresh = ClaimScheduleItem("c-low-new", "low", waiting_hours=1.0, evidence_readiness=0.2, submitted_seq=3)
    heap.push_or_update(low_fresh)
    heap.push_or_update(crit_new)
    heap.push_or_update(low_old)
    first, _ = heap.pop_next()  # aged or critical comes before fresh low
    assert first.claim_id in {"c-low-old", "c-crit"}
    # Ensure low_fresh comes last
    second, _ = heap.pop_next()
    third, _ = heap.pop_next()
    assert {first.claim_id, second.claim_id} == {"c-low-old", "c-crit"}
    assert third.claim_id == "c-low-new"

    # Constraint-aware Dijkstra vs distance-only
    g = CustodyGraph()
    g.add_node(GraphNode("A", "A", "Library", is_active=True))
    g.add_node(GraphNode("B", "B", "Closed Hall", is_active=True))
    g.add_node(GraphNode("C", "C", "Vault", is_active=True))
    g.add_node(GraphNode("D", "D", "South Gate", is_active=True))
    g.add_edge(GraphEdge("A", "B", 30.0, 1.0, is_open=False))
    g.add_edge(GraphEdge("B", "C", 30.0, 1.0, is_open=True))
    g.add_edge(GraphEdge("A", "D", 100.0, 2.0, is_open=True))
    g.add_edge(GraphEdge("D", "C", 100.0, 2.0, is_open=True))

    naive = g.shortest_path("A", "C", constraint_aware=False)
    aware = g.shortest_path("A", "C", constraint_aware=True)
    assert naive.path_ids == ["A", "B", "C"]
    assert aware.feasible and aware.path_ids == ["A", "D", "C"]


def test_fingerprinting_visual_and_qr_decoding():
    img_a = _make_png_bytes((20, 30, 40))
    img_b = _make_png_bytes((220, 210, 200))
    fa = compute_image_features(img_a)
    fb = compute_image_features(img_b)
    assert visual_similarity(fa.embedding, fa.embedding, fa.perceptual_hash, fa.perceptual_hash) == 1.0
    assert (visual_similarity(fa.embedding, fb.embedding, fa.perceptual_hash, fb.perceptual_hash) or 0.0) < 0.9

    fp1 = compute_asset_fingerprint("sec", category="electronics", brand="Dell", model="XPS", color="Black", serial_number="SN1", perceptual_hash=fa.perceptual_hash)
    fp2 = compute_asset_fingerprint("sec", category="electronics", brand="Dell", model="XPS", color="Black", serial_number="SN2", perceptual_hash=fa.perceptual_hash)
    assert fp1 != fp2

    # Verify SVG QR code decodes accurately via OpenCV QRCodeDetector
    payload = "ASSETTRACE:test-token-12345"
    svg = generate_qr_svg(payload, box_size=8)
    assert "<svg" in svg
    # Rasterize rects from SVG onto white numpy array to verify scannability
    import re

    size_m = re.search(r'width="(\d+)"', svg)
    assert size_m
    px = int(size_m.group(1))
    canvas = np.full((px, px, 3), 255, dtype=np.uint8)
    for x, y, w, h in re.findall(r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"/>', svg):
        xi, yi, wi, hi = int(x), int(y), int(w), int(h)
        canvas[yi : yi + hi, xi : xi + wi] = (0, 0, 0)
    decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(canvas)
    assert decoded == payload


def test_amrs_missing_evidence_normalization_and_custody_tamper():
    now = datetime.now(UTC)
    lost = MatchInputItem(
        id="L1",
        category="electronics",
        brand="Dell",
        model="XPS 13",
        color="Black",
        title="Lost black Dell XPS 13 laptop",
        description="Black Dell XPS 13 with blue sticker near library",
        location_id="LOC1",
        timestamp=now - timedelta(hours=2),
        image_embedding=None,  # Missing image!
    )
    f_match = MatchInputItem(
        id="F1",
        category="electronics",
        brand="Dell",
        model="XPS 13",
        color="Black",
        title="Black Dell XPS 13 Laptop",
        description="Found at Library with blue sticker",
        location_id="LOC1",
        timestamp=now,
    )
    f_other = MatchInputItem(
        id="F2",
        category="bag",
        brand="Nike",
        model="Brasilia",
        color="Red",
        title="Red Nike Backpack",
        description="Found at Gym",
        location_id="LOC2",
        timestamp=now - timedelta(days=5),
    )
    ranked = rank_candidates_amrs(lost, [f_other, f_match], adaptive=True, normalize_missing=True)
    assert ranked[0].found_asset_id == "F1"
    assert "visual" in ranked[0].missing_modalities
    assert abs(sum(ranked[0].weights_used.values()) - 1.0) < 0.01

    # Custody tamper detection
    ts1 = "2026-12-01T10:00:00+00:00"
    h1 = compute_canonical_event_hash(
        asset_id="A1",
        sequence_num=1,
        event_type="ASSET_REGISTERED",
        actor_user_id="u1",
        previous_status="FOUND",
        new_status="IN_CUSTODY",
        previous_location_id="L1",
        new_location_id="L1",
        notes="Init",
        event_timestamp=ts1,
        prev_event_hash="0" * 64,
    )
    ev1 = CustodyEvent(
        organization_id="o1",
        asset_id="A1",
        sequence_num=1,
        event_type="ASSET_REGISTERED",
        actor_user_id="u1",
        previous_status="FOUND",
        new_status="IN_CUSTODY",
        previous_location_id="L1",
        new_location_id="L1",
        notes="Init",
        event_timestamp=ts1,
        prev_event_hash="0" * 64,
        event_hash=h1,
    )
    cp = CustodyCheckpoint(
        organization_id="o1",
        asset_id="A1",
        last_sequence_num=1,
        last_event_hash=h1,
        checkpoint_signature=sign_checkpoint("A1", 1, h1),
    )
    assert verify_custody_chain([ev1], cp)["valid"] is True
    ev1.notes = "TAMPERED"
    res = verify_custody_chain([ev1], cp)
    assert res["valid"] is False
    assert len(res["anomalies"]) >= 1


def test_assettrace_full_api_workflow_and_security(client):
    reg_a = client.post(
        "/api/v1/auth/register",
        json={
            "email": "at_admin@example.com",
            "password": "StrongPassword123!",
            "full_name": "Campus Admin",
            "organization_name": "Campus Recovery A",
            "country_code": "IN",
        },
    )
    assert reg_a.status_code == 201
    hdr_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}

    reg_b = client.post(
        "/api/v1/auth/register",
        json={
            "email": "at_other@example.com",
            "password": "StrongPassword123!",
            "full_name": "Other Admin",
            "organization_name": "Campus Recovery B",
            "country_code": "IN",
        },
    )
    hdr_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    # Add an auditor member (non-staff) to verify protected_attributes masking
    client.post(
        "/api/v1/organization/members",
        headers=hdr_a,
        json={
            "email": "student_aud@example.com",
            "full_name": "Student Auditor",
            "password": "StrongPassword123!",
            "role": "auditor",
        },
    )
    login_aud = client.post(
        "/api/v1/auth/login",
        json={"email": "student_aud@example.com", "password": "StrongPassword123!"},
    )
    hdr_aud = {"Authorization": f"Bearer {login_aud.json()['access_token']}"}

    # Create locations & edge
    l1 = client.post("/api/v1/assettrace/locations", headers=hdr_a, json={"code": "LIB", "name": "Central Library"}).json()["id"]
    l2 = client.post("/api/v1/assettrace/locations", headers=hdr_a, json={"code": "SEC", "name": "Security Vault"}).json()["id"]
    client.post(
        "/api/v1/assettrace/edges",
        headers=hdr_a,
        json={"from_location_id": l1, "to_location_id": l2, "distance_meters": 150, "estimated_minutes": 3},
    )

    # Register found laptop with protected serial
    fa = client.post(
        "/api/v1/assettrace/found-assets",
        headers=hdr_a,
        json={
            "asset_tag": "AST-LAP-101",
            "category": "electronics",
            "brand": "Dell",
            "model": "XPS 13",
            "color": "Black",
            "title": "Black Dell XPS 13 Laptop",
            "description": "Found on second floor reading table",
            "found_location_id": l1,
            "current_location_id": l2,
            "criticality": "critical",
            "serial_number": "SN-SECRET-999",
        },
    )
    assert fa.status_code == 201
    asset_id = fa.json()["id"]

    # Non-staff user cannot see protected_attributes
    aud_list = client.get("/api/v1/assettrace/found-assets", headers=hdr_aud).json()["items"]
    assert "protected_attributes" not in aud_list[0]

    # Cross-org isolation
    assert client.get(f"/api/v1/assettrace/assets/{asset_id}/custody", headers=hdr_b).status_code == 404

    # Lost report + duplicate guard + AMRS match
    lr = client.post(
        "/api/v1/assettrace/lost-reports",
        headers=hdr_aud,
        json={
            "category": "electronics",
            "brand": "Dell",
            "model": "XPS 13",
            "color": "Black",
            "title": "Lost Black Dell XPS 13",
            "description": "Left at library reading table",
            "last_known_location_id": l1,
        },
    )
    assert lr.status_code == 201
    report_id = lr.json()["id"]

    dup_lr = client.post(
        "/api/v1/assettrace/lost-reports",
        headers=hdr_aud,
        json={"category": "electronics", "title": "Lost Black Dell XPS 13", "description": "Duplicate"},
    )
    assert dup_lr.status_code == 409

    matches = client.post(f"/api/v1/assettrace/lost-reports/{report_id}/match", headers=hdr_aud)
    assert matches.status_code == 200
    assert matches.json()["candidates"][0]["found_asset"]["id"] == asset_id

    # Claim with matching serial + proof of purchase -> sufficient_evidence
    clm = client.post(
        "/api/v1/assettrace/claims",
        headers=hdr_aud,
        json={
            "found_asset_id": asset_id,
            "lost_report_id": report_id,
            "evidence": [
                {
                    "evidence_type": "serial_number",
                    "summary": "Matched manufacturer box serial",
                    "protected_payload": {"serial_number": "SN-SECRET-999"},
                },
                {
                    "evidence_type": "proof_of_purchase",
                    "summary": "Original tax invoice #INV-DELL-442",
                    "protected_payload": {"invoice_id": "INV-DELL-442"},
                },
            ],
        },
    )
    assert clm.status_code == 201
    claim_id = clm.json()["id"]
    assert clm.json()["evidence_decision"] == "sufficient_evidence"

    # Non-reviewer cannot approve claim
    assert client.post(
        f"/api/v1/assettrace/claims/{claim_id}/review",
        headers=hdr_aud,
        json={"decision": "APPROVED", "reason": "Unauthorized attempt"},
    ).status_code == 403

    # Admin approves claim -> RETURN_AUTHORIZED
    rev = client.post(
        f"/api/v1/assettrace/claims/{claim_id}/review",
        headers=hdr_a,
        json={"decision": "APPROVED", "reason": "Serial verified"},
    )
    assert rev.status_code == 200
    assert rev.json()["asset_status"] == "RETURN_AUTHORIZED"

    # Generate single-use QR handover token and redeem
    tok_res = client.post(
        f"/api/v1/assettrace/claims/{claim_id}/handover-token",
        headers=hdr_aud,
        json={"expires_in_minutes": 30},
    )
    assert tok_res.status_code == 200
    raw_tok = tok_res.json()["raw_token"]
    assert "<svg" in tok_res.json()["qr_svg"]

    redeem1 = client.post(
        "/api/v1/assettrace/handover/redeem",
        headers=hdr_a,
        json={"raw_token": raw_tok},
    )
    assert redeem1.status_code == 200
    assert redeem1.json()["asset_status"] == "RETURNED"

    # Duplicate redemption prevented
    redeem2 = client.post(
        "/api/v1/assettrace/handover/redeem",
        headers=hdr_a,
        json={"raw_token": raw_tok},
    )
    assert redeem2.status_code == 409

    # Verify custody chain integrity
    custody = client.get(f"/api/v1/assettrace/assets/{asset_id}/custody", headers=hdr_a)
    assert custody.status_code == 200
    assert custody.json()["integrity"]["valid"] is True
    assert custody.json()["integrity"]["event_count"] >= 3

    # Analytics & Reproducible Benchmark Export
    an = client.get("/api/v1/assettrace/analytics/summary", headers=hdr_a)
    assert an.status_code == 200
    assert an.json()["metrics"]["returned_assets"] >= 1

    bench = client.post("/api/v1/assettrace/research/run?seed=42", headers=hdr_a)
    assert bench.status_code == 200
    run_id = bench.json()["id"]
    assert bench.json()["results"]["custody_integrity"]["tamper_detection_rate"] == 1.0
    assert client.get(f"/api/v1/assettrace/research/runs/{run_id}/export?format=csv", headers=hdr_a).status_code == 200
