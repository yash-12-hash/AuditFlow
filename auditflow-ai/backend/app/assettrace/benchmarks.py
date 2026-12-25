import random
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from app.assettrace.custody import compute_canonical_event_hash, sign_checkpoint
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
from app.assettrace.matching import MatchInputItem, rank_candidates_amrs


def _build_synthetic_corpus(n: int = 80, seed: int = 42) -> tuple[list[MatchInputItem], list[tuple[MatchInputItem, str]]]:
    rng = random.Random(seed)
    categories = [
        ("electronics", [("Dell", "XPS 13", "Black"), ("Apple", "MacBook Pro", "Silver"), ("Sony", "WH-1000XM5", "Black")]),
        ("bag", [("NorthFace", "Borealis", "Navy"), ("Samsonite", "Classic", "Black"), ("Nike", "Brasilia", "Grey")]),
        ("clothing", [("Uniqlo", "UltraLight", "Olive"), ("Levi", "Denim Jacket", "Blue"), ("Zara", "Wool Coat", "Charcoal")]),
        ("identity_document", [("Campus", "Student ID", "White"), ("Library", "Access Card", "Blue")]),
    ]
    locs = ["LOC-LIB", "LOC-LAB", "LOC-CAFE", "LOC-AUD", "LOC-GYM"]
    base_time = datetime(2026, 11, 15, 10, 0, tzinfo=UTC)

    found_items: list[MatchInputItem] = []
    queries: list[tuple[MatchInputItem, str]] = []

    for i in range(n):
        cat, variants = categories[i % len(categories)]
        brand, model, color = variants[i % len(variants)]
        loc = locs[i % len(locs)]
        dt = base_time + timedelta(hours=i * 2)
        emb = [round(rng.uniform(0.1, 0.9), 4) for _ in range(16)]
        f_item = MatchInputItem(
            id=f"F-{i:04d}",
            category=cat,
            brand=brand,
            model=model,
            color=color,
            title=f"{color} {brand} {model} item-{i}",
            description=f"Found {color} {brand} {model} near {loc} with sticker #{i}",
            location_id=loc,
            timestamp=dt,
            image_embedding=emb,
            perceptual_hash=f"{i:016x}",
        )
        found_items.append(f_item)

        # Every 2nd item gets a challenging lost query (incomplete attributes, missing image, or synonym)
        if i % 2 == 0 and len(queries) < 40:
            missing_img = i % 4 == 0
            incomplete_attr = i % 6 == 0
            q_emb = [round(x + rng.uniform(-0.04, 0.04), 4) for x in emb] if not missing_img else None
            q_title = f"{color} {'notebook' if model == 'MacBook Pro' else model} lost"
            q_item = MatchInputItem(
                id=f"L-{i:04d}",
                category=cat,
                brand=None if incomplete_attr else brand,
                model=None if incomplete_attr else model,
                color=color,
                title=q_title,
                description=f"Lost my {q_title} sticker #{i}",
                location_id=loc,
                timestamp=dt - timedelta(hours=3),
                time_uncertain=(i % 8 == 0),
                distinguishing_features=f"sticker #{i}",
                image_embedding=q_emb,
                perceptual_hash=f"{i:016x}" if not missing_img else None,
            )
            queries.append((q_item, f_item.id))

    return found_items, queries


def run_matching_benchmark(dataset_size: int = 80, seed: int = 42) -> dict[str, Any]:
    found_items, queries = _build_synthetic_corpus(dataset_size, seed)
    configs: list[tuple[str, dict[str, bool]]] = [
        ("B1_keyword_only", dict(adaptive=False, normalize_missing=False, use_visual=False, use_text=True, use_location=False, use_temporal=False, use_attribute=False)),
        ("B3_image_only", dict(adaptive=False, normalize_missing=False, use_visual=True, use_text=False, use_location=False, use_temporal=False, use_attribute=False)),
        ("B4_fixed_multimodal", dict(adaptive=False, normalize_missing=False, use_visual=True, use_text=True, use_location=True, use_temporal=True, use_attribute=True)),
        ("P1_adaptive_multimodal", dict(adaptive=True, normalize_missing=True, use_visual=True, use_text=True, use_location=True, use_temporal=True, use_attribute=True)),
        ("ABL_no_visual", dict(adaptive=True, normalize_missing=True, use_visual=False, use_text=True, use_location=True, use_temporal=True, use_attribute=True)),
        ("ABL_no_text", dict(adaptive=True, normalize_missing=True, use_visual=True, use_text=False, use_location=True, use_temporal=True, use_attribute=True)),
        ("ABL_no_missing_norm", dict(adaptive=True, normalize_missing=False, use_visual=True, use_text=True, use_location=True, use_temporal=True, use_attribute=True)),
    ]

    summary: dict[str, Any] = {}
    for name, kw in configs:
        t0 = time.perf_counter()
        top1_hits = 0
        top5_hits = 0
        rr_sum = 0.0
        for q_item, target_id in queries:
            ranked = rank_candidates_amrs(
                q_item,
                found_items,
                top_k=5,
                adaptive=kw["adaptive"],
                normalize_missing=kw["normalize_missing"],
                use_visual=kw["use_visual"],
                use_text=kw["use_text"],
                use_location=kw["use_location"],
                use_temporal=kw["use_temporal"],
                use_attribute=kw["use_attribute"],
            )
            ids = [r.found_asset_id for r in ranked]
            if ids and ids[0] == target_id:
                top1_hits += 1
            if target_id in ids:
                top5_hits += 1
                rr_sum += 1.0 / (ids.index(target_id) + 1)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        n_q = len(queries)
        summary[name] = {
            "precision_at_1": round(top1_hits / n_q, 4),
            "recall_at_5": round(top5_hits / n_q, 4),
            "mrr": round(rr_sum / n_q, 4),
            "total_latency_ms": elapsed_ms,
            "avg_query_ms": round(elapsed_ms / n_q, 3),
        }
    return summary


def run_scheduling_benchmark(seed: int = 42) -> dict[str, Any]:
    rng = random.Random(seed)
    items: list[ClaimScheduleItem] = []
    for i in range(60):
        crit = rng.choices(["critical", "high", "medium", "low"], weights=[15, 25, 40, 20])[0]
        items.append(
            ClaimScheduleItem(
                claim_id=f"CLM-{i:03d}",
                criticality=crit,
                waiting_hours=rng.uniform(1.0, 56.0),
                evidence_readiness=rng.uniform(0.2, 1.0),
                submitted_seq=i,
            )
        )

    # 1. FIFO
    fifo_order = sorted(items, key=lambda x: x.submitted_seq)
    fifo_crit_waits = [idx * 10.0 + it.waiting_hours for idx, it in enumerate(fifo_order) if it.criticality == "critical"]

    # 2. Dynamic Risk-Aware Min-Heap with Aging
    heap = DynamicClaimMinHeap()
    for it in items:
        heap.push_or_update(it)
    dyn_order: list[ClaimScheduleItem] = []
    while True:
        popped = heap.pop_next()
        if not popped:
            break
        dyn_order.append(popped[0])

    dyn_crit_waits = [idx * 10.0 + it.waiting_hours for idx, it in enumerate(dyn_order) if it.criticality == "critical"]
    low_items_positions = [idx for idx, it in enumerate(dyn_order) if it.criticality == "low"]
    starvation_count = sum(1 for pos in low_items_positions if pos >= len(dyn_order) - 2 and dyn_order[pos].waiting_hours > 48.0)

    return {
        "FIFO": {
            "mean_critical_wait_units": round(sum(fifo_crit_waits) / len(fifo_crit_waits), 2),
            "total_claims": len(items),
        },
        "Dynamic_Risk_MinHeap": {
            "mean_critical_wait_units": round(sum(dyn_crit_waits) / len(dyn_crit_waits), 2),
            "starvation_count": starvation_count,
            "total_claims": len(items),
        },
    }


def run_custody_tamper_benchmark() -> dict[str, Any]:
    """Simulate edit, delete, insert, and reorder attacks on a 10-event custody chain."""
    asset_id = "ASSET-TAMPER-TEST"
    events = []
    prev_h = "0" * 64
    for seq in range(1, 11):
        ts = f"2026-12-01T10:{seq:02d}:00+00:00"
        h = compute_canonical_event_hash(
            asset_id=asset_id,
            sequence_num=seq,
            event_type="TRANSFER",
            actor_user_id="staff-1",
            previous_status="IN_CUSTODY",
            new_status="IN_CUSTODY",
            previous_location_id=f"L{seq-1}",
            new_location_id=f"L{seq}",
            notes="Routine transfer",
            event_timestamp=ts,
            prev_event_hash=prev_h,
        )
        events.append({"seq": seq, "ts": ts, "prev": prev_h, "hash": h, "notes": "Routine transfer"})
        prev_h = h

    cp_sig = sign_checkpoint(asset_id, 10, prev_h)

    def _verify(ev_list: list[dict[str, Any]]) -> bool:
        exp_prev = "0" * 64
        exp_seq = 1
        for e in ev_list:
            if e["seq"] != exp_seq or e["prev"] != exp_prev:
                return False
            re_h = compute_canonical_event_hash(
                asset_id=asset_id,
                sequence_num=e["seq"],
                event_type="TRANSFER",
                actor_user_id="staff-1",
                previous_status="IN_CUSTODY",
                new_status="IN_CUSTODY",
                previous_location_id=f"L{e['seq']-1}",
                new_location_id=f"L{e['seq']}",
                notes=e["notes"],
                event_timestamp=e["ts"],
                prev_event_hash=e["prev"],
            )
            if re_h != e["hash"]:
                return False
            exp_prev = e["hash"]
            exp_seq += 1
        return sign_checkpoint(asset_id, ev_list[-1]["seq"], ev_list[-1]["hash"]) == cp_sig

    # 4 attack scenarios
    edited = [dict(x) for x in events]
    edited[4]["notes"] = "TAMPERED_NOTE"
    deleted = [dict(x) for x in events if x["seq"] != 5]
    reordered = [dict(x) for x in events]
    reordered[2], reordered[3] = reordered[3], reordered[2]
    truncated = [dict(x) for x in events[:-1]]  # Delete tail event (caught by checkpoint!)

    attacks = {
        "payload_edit_detected": not _verify(edited),
        "middle_delete_detected": not _verify(deleted),
        "reorder_detected": not _verify(reordered),
        "tail_truncation_detected_by_checkpoint": not _verify(truncated),
    }
    detected = sum(1 for v in attacks.values() if v)
    return {
        "tamper_detection_rate": round(detected / len(attacks), 4),
        "attacks": attacks,
    }


def run_routing_and_dsa_scaling_benchmark() -> dict[str, Any]:
    # Routing comparison: closed corridor blocks naive distance-only route
    g = CustodyGraph()
    for code, name, active in [("N1", "Library Desk", True), ("N2", "Main Corridor", True), ("N3", "Central Vault", True), ("N4", "North Annex", True)]:
        g.add_node(GraphNode(id=code, code=code, name=name, is_active=active))
    g.add_edge(GraphEdge("N1", "N2", 50.0, 1.0, is_open=False))  # Closed corridor
    g.add_edge(GraphEdge("N2", "N3", 50.0, 1.0, is_open=True))
    g.add_edge(GraphEdge("N1", "N4", 120.0, 2.5, is_open=True))
    g.add_edge(GraphEdge("N4", "N3", 110.0, 2.0, is_open=True))

    dist_only = g.shortest_path("N1", "N3", constraint_aware=False)
    constrained = g.shortest_path("N1", "N3", constraint_aware=True)

    # DSA Scaling across 100, 1000, 5000 records
    scaling: list[dict[str, Any]] = []
    for size in (100, 1000, 5000):
        hm = AssetHashMap()
        trie = PrefixTrie()
        bm25 = InvertedIndexBM25()
        t_build = time.perf_counter()
        for i in range(size):
            tag = f"AST-{i:05d}"
            hm.put(tag, {"id": i})
            trie.insert(tag, {"id": i, "asset_tag": tag})
            bm25.add_document(tag, f"Black Dell Laptop Latitude {i} Library")
        build_ms = round((time.perf_counter() - t_build) * 1000, 2)

        t_lookup = time.perf_counter()
        for i in range(min(size, 200)):
            hm.get(f"AST-{i:05d}")
            trie.search_prefix("AST-00", limit=5)
        lookup_ms = round((time.perf_counter() - t_lookup) * 1000, 3)

        scaling.append(
            {
                "records": size,
                "index_build_ms": build_ms,
                "batch_200_lookup_prefix_ms": lookup_ms,
                "hashmap_load_factor": hm.stats()["load_factor"],
                "hashmap_collisions": hm.stats()["collisions"],
            }
        )

    return {
        "routing": {
            "distance_only_path": dist_only.path_names,
            "distance_only_ignores_closed_corridor": "Main Corridor" in dist_only.path_names,
            "constraint_aware_path": constrained.path_names,
            "constraint_aware_feasible": constrained.feasible,
            "excluded_reasons": constrained.excluded_reasons,
        },
        "dsa_scaling": scaling,
    }


def execute_full_benchmark_suite(seed: int = 42) -> dict[str, Any]:
    return {
        "matching_and_ablation": run_matching_benchmark(dataset_size=80, seed=seed),
        "scheduling": run_scheduling_benchmark(seed=seed),
        "custody_integrity": run_custody_tamper_benchmark(),
        "routing_and_dsa_scaling": run_routing_and_dsa_scaling_benchmark(),
    }
