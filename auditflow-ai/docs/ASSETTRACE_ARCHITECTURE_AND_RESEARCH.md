# AssetTrace 2.0 — Architecture, Research Traceability & Experimental Evaluation

## 1. Existing System & Competitive Analysis

### Academic Baseline: CampusFind (`kaushiki-d-nayak/CampusFind`)
| Feature | Evidence Category | Notes |
|---|---|---|
| User registration & login | Confirmed present | PHP + MySQL session auth |
| Lost & found item reporting | Confirmed present | CRUD listings |
| Admin dashboard | Confirmed present | Basic listing management |
| Multimodal similarity (image + text + geo + temporal) | Confirmed absent from inspected implementation | Keyword/manual browsing only |
| Independent ownership evidence verification | Confirmed absent from inspected implementation | No confidence scoring or protected attribute separation |
| Dynamic claim scheduling (Min-Heap + aging) | Confirmed absent from inspected implementation | Manual/list order |
| Tamper-evident hash-chained custody ledger | Confirmed absent from inspected implementation | Mutable MySQL rows |
| Constraint-aware custody routing | Confirmed absent from inspected implementation | No graph routing |

### Commercial Benchmark: NotLost (`https://notlost.com/`)
| Feature | Evidence Category | Notes |
|---|---|---|
| Digital registration & online reporting | Confirmed present | Documented public web forms |
| Image recognition & automated matching | Confirmed present | Documented AI registration/matching |
| Multi-site visibility, roles & digital audit trail | Confirmed present | Enterprise management workflows |
| Specific AMRS renormalization formula / HMAC checkpoints | Not publicly documented | Internal algorithms proprietary |

---

## 2. Literature Review & Research Gap Matrix

| Gap ID | Research Problem | Representative Literature / Basis | AssetTrace 2.0 Implementation | Verification |
|---|---|---|---|---|
| RG-01 | Incomplete & inconsistent asset matching | Multi-modal retrieval & BM25 + semantic fusion (arXiv:2403.11593; Okapi BM25) | `rank_candidates_amrs` with category-adaptive weights & missing-modality renormalization ([matching.py](file:///d:/CP/EDI/auditflow-ai/backend/app/assettrace/matching.py)) | `run_matching_benchmark` & `test_assettrace.py` |
| RG-02 | Similar-looking asset disambiguation | Perceptual dHash + keyed attribute hashing | `compute_asset_fingerprint` (HMAC-SHA256) + 32-dim image embedding + dHash ([fingerprinting.py](file:///d:/CP/EDI/auditflow-ai/backend/app/assettrace/fingerprinting.py)) | `test_fingerprinting_visual_and_qr_decoding` |
| RG-03 | Ownership verification uncertainty | Separation of retrieval similarity from proof-of-ownership | `evaluate_ownership_evidence` independent score + `insufficient_evidence` / `requires_manual_verification` / `sufficient_evidence` | `test_assettrace_full_api_workflow_and_security` |
| RG-04 | Lack of matching transparency | Explainable multi-attribute retrieval | Per-modality breakdown, missing-modality list, conflicting attributes, role-scoped explanations | `/assettrace/matching` UI & API |
| RG-05 | Inefficient FIFO/static claim scheduling | Dynamic priority queues with aging | `DynamicClaimMinHeap` with criticality + bounded aging + readiness + lazy invalidation ([dsa.py](file:///d:/CP/EDI/auditflow-ai/backend/app/assettrace/dsa.py)) | `run_scheduling_benchmark` |
| RG-06 | Mutable custody record integrity | SHA-256 hash chaining + HMAC checkpoints | `append_custody_event` & `verify_custody_chain` ([custody.py](file:///d:/CP/EDI/auditflow-ai/backend/app/assettrace/custody.py)) | `run_custody_tamper_benchmark` (100% detection across edit/delete/reorder/truncate) |
| RG-07 | Static distance-only custody routing | Constraint-filtered Dijkstra shortest path | `CustodyGraph.shortest_path` filtering closed corridors, accessibility, capacity & staff availability | `run_routing_and_dsa_scaling_benchmark` |
| RG-08 | Reactive loss-property management | Privacy-preserving aggregate hotspot analytics | `/assettrace/analytics/summary` aggregate category/location counts & historical-frequency baseline | `/assettrace/analytics` |
| RG-09 | Limited reproducible evaluation | Seeded synthetic corpus + ablation studies | `execute_full_benchmark_suite` + CSV/JSON exports ([benchmarks.py](file:///d:/CP/EDI/auditflow-ai/backend/app/assettrace/benchmarks.py)) | `/assettrace/research` |

---

## 3. Data Structures & Algorithmic Complexity

| Structure | Implementation | Average Time | Worst-Case / Notes |
|---|---|---|---|
| `AssetHashMap` | Separate chaining with FNV-1a & 0.75 resize | O(1) lookup/insert | O(n) worst-case chain collision |
| `PrefixTrie` | Character-indexed prefix tree | O(L + k) for prefix length L, k results | Bounded 20 payloads/node |
| `InvertedIndexBM25` | Term postings + synonym normalization | O(q * df_avg) | Sub-millisecond on 1k–5k items |
| `DynamicClaimMinHeap` | Binary heap + lazy invalidation map | O(log n) push/update, O(log n) amortized pop | `recalculate_all` is O(n log n) |
| `CustodyGraph` (Dijkstra) | Adjacency list + binary min-heap | O((V + E) log V) | Excludes infeasible edges pre-relaxation |
| `CustodyEvent` Chain | Canonical JSON SHA-256 + HMAC-SHA256 | O(1) append, O(m) full verify | Checkpoints detect tail truncation |

---

## 4. Security & Privacy Controls
- **Protected Attribute Separation**: `protected_attributes` (serial numbers, internal verification notes) are stripped from public/non-staff `found-assets` responses and `MatchCandidate` listings.
- **Single-Use QR Handover**: QR SVG encodes only an opaque random token (`ASSETTRACE:<token>`), never personal or evidence payloads. Redemption performs an atomic `status == 'ACTIVE'` update, rejecting duplicate, expired, revoked, or mismatched-asset attempts.
- **State Machine Enforcement**: `ALLOWED_ASSET_TRANSITIONS` and `ALLOWED_CLAIM_TRANSITIONS` guard lifecycle updates and block concurrent dual approvals on competing claims.
