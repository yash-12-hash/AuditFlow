import heapq
import math
import re
from dataclasses import dataclass, field
from typing import Any


class AssetHashMap:
    """Separate-chaining HashMap for direct O(1) average-case asset lookup by key/tag."""

    def __init__(self, initial_capacity: int = 64, max_load_factor: float = 0.75):
        self._capacity = max(16, initial_capacity)
        self._max_load = max_load_factor
        self._buckets: list[list[tuple[str, Any]]] = [[] for _ in range(self._capacity)]
        self._size = 0
        self.collisions = 0

    def _hash(self, key: str) -> int:
        # FNV-1a 32-bit hash for deterministic bucket mapping
        h = 0x811C9DC5
        for ch in key.encode("utf-8"):
            h ^= ch
            h = (h * 0x01000193) & 0xFFFFFFFF
        return h % self._capacity

    def _rehash(self) -> None:
        old_buckets = self._buckets
        self._capacity *= 2
        self._buckets = [[] for _ in range(self._capacity)]
        self._size = 0
        self.collisions = 0
        for bucket in old_buckets:
            for k, v in bucket:
                self.put(k, v)

    def put(self, key: str, value: Any) -> None:
        if (self._size + 1) / self._capacity > self._max_load:
            self._rehash()
        idx = self._hash(key)
        bucket = self._buckets[idx]
        for i, (k, _) in enumerate(bucket):
            if k == key:
                bucket[i] = (key, value)
                return
        if bucket:
            self.collisions += 1
        bucket.append((key, value))
        self._size += 1

    def get(self, key: str, default: Any = None) -> Any:
        idx = self._hash(key)
        for k, v in self._buckets[idx]:
            if k == key:
                return v
        return default

    def stats(self) -> dict[str, Any]:
        non_empty = sum(1 for b in self._buckets if b)
        max_chain = max((len(b) for b in self._buckets), default=0)
        return {
            "size": self._size,
            "capacity": self._capacity,
            "load_factor": round(self._size / self._capacity, 4),
            "collisions": self.collisions,
            "non_empty_buckets": non_empty,
            "max_chain_length": max_chain,
        }


class _TrieNode:
    __slots__ = ("children", "items")

    def __init__(self) -> None:
        self.children: dict[str, _TrieNode] = {}
        self.items: list[dict[str, Any]] = []


class PrefixTrie:
    """Case-insensitive Trie for prefix autocomplete across asset tags, brands, and titles."""

    def __init__(self) -> None:
        self.root = _TrieNode()

    def insert(self, key: str, payload: dict[str, Any]) -> None:
        clean = key.strip().lower()
        if not clean:
            return
        node = self.root
        for ch in clean:
            if ch not in node.children:
                node.children[ch] = _TrieNode()
            node = node.children[ch]
        if len(node.items) < 20:
            node.items.append(payload)

    def search_prefix(self, prefix: str, limit: int = 10) -> list[dict[str, Any]]:
        clean = prefix.strip().lower()
        if not clean:
            return []
        node = self.root
        for ch in clean:
            if ch not in node.children:
                return []
            node = node.children[ch]

        results: list[dict[str, Any]] = []
        stack = [node]
        seen_ids: set[str] = set()
        while stack and len(results) < limit:
            curr = stack.pop()
            for item in curr.items:
                item_id = str(item.get("id", item.get("asset_tag", "")))
                if item_id not in seen_ids:
                    seen_ids.add(item_id)
                    results.append(item)
                    if len(results) >= limit:
                        break
            for child in reversed(list(curr.children.values())):
                stack.append(child)
        return results


SYNONYM_MAP: dict[str, str] = {
    "notebook": "laptop",
    "macbook": "laptop",
    "thinkpad": "laptop",
    "ultrabook": "laptop",
    "cellphone": "phone",
    "smartphone": "phone",
    "mobile": "phone",
    "iphone": "phone",
    "rucksack": "backpack",
    "bagpack": "backpack",
    "knapsack": "backpack",
    "satchel": "bag",
    "handbag": "bag",
    "purse": "wallet",
    "billfold": "wallet",
    "airpods": "earbuds",
    "earphones": "earbuds",
    "headphones": "earbuds",
    "spectacles": "glasses",
    "eyeglasses": "glasses",
    "idcard": "id",
    "badge": "id",
    "passport": "id",
    "charger": "adapter",
    "powerbank": "battery",
}


def tokenize_with_synonyms(text: str) -> list[str]:
    raw_tokens = re.findall(r"[a-z0-9]+", text.lower())
    out: list[str] = []
    for tok in raw_tokens:
        if len(tok) <= 1:
            continue
        out.append(tok)
        canonical = SYNONYM_MAP.get(tok)
        if canonical and canonical != tok:
            out.append(canonical)
    return out


class InvertedIndexBM25:
    """Inverted index with Okapi BM25 ranking and synonym normalization."""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.postings: dict[str, dict[str, int]] = {}
        self.doc_lengths: dict[str, int] = {}
        self.avg_dl = 0.0
        self.num_docs = 0

    def add_document(self, doc_id: str, text: str) -> None:
        tokens = tokenize_with_synonyms(text)
        self.doc_lengths[doc_id] = len(tokens)
        self.num_docs = len(self.doc_lengths)
        total_len = sum(self.doc_lengths.values())
        self.avg_dl = (total_len / self.num_docs) if self.num_docs else 0.0

        tf_map: dict[str, int] = {}
        for t in tokens:
            tf_map[t] = tf_map.get(t, 0) + 1
        for term, tf in tf_map.items():
            self.postings.setdefault(term, {})[doc_id] = tf

    def score_query(self, query_text: str) -> dict[str, float]:
        if self.num_docs == 0 or self.avg_dl == 0:
            return {}
        q_tokens = set(tokenize_with_synonyms(query_text))
        scores: dict[str, float] = {}
        for term in q_tokens:
            doc_freqs = self.postings.get(term)
            if not doc_freqs:
                continue
            df = len(doc_freqs)
            idf = math.log(1.0 + (self.num_docs - df + 0.5) / (df + 0.5))
            for doc_id, tf in doc_freqs.items():
                dl = self.doc_lengths[doc_id]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self.avg_dl))
                scores[doc_id] = scores.get(doc_id, 0.0) + idf * (tf * (self.k1 + 1.0) / denom)
        if not scores:
            return {}
        max_s = max(scores.values())
        if max_s <= 0:
            return {}
        return {doc_id: round(min(1.0, s / max_s), 4) for doc_id, s in scores.items()}


CRITICALITY_WEIGHTS: dict[str, float] = {
    "critical": 40.0,
    "high": 25.0,
    "medium": 12.0,
    "low": 4.0,
}


@dataclass
class ClaimScheduleItem:
    claim_id: str
    criticality: str
    waiting_hours: float
    evidence_readiness: float  # 0..1 (higher = verification ready)
    reviewer_load_penalty: float = 0.0
    submitted_seq: int = 0
    needs_extra_review: bool = False


def compute_dynamic_priority(item: ClaimScheduleItem, aging_rate_per_hour: float = 1.2) -> tuple[float, str]:
    """
    Compute dynamic risk-aware priority score (0..100, higher = more urgent).
    Aging prevents starvation of low-criticality claims over time.
    """
    base = CRITICALITY_WEIGHTS.get(item.criticality.lower(), 12.0)
    # Bounded aging curve (accelerates after 24h to prevent starvation)
    aging_boost = min(38.0, item.waiting_hours * aging_rate_per_hour)
    if item.waiting_hours >= 48.0:
        aging_boost = min(48.0, aging_boost + 10.0)
    readiness_boost = item.evidence_readiness * 15.0
    extra_review_boost = 7.0 if item.needs_extra_review else 0.0
    raw = base + aging_boost + readiness_boost + extra_review_boost - item.reviewer_load_penalty
    score = round(max(1.0, min(100.0, raw)), 2)

    if score >= 75.0:
        tier = "critical"
    elif score >= 50.0:
        tier = "high"
    elif score >= 25.0:
        tier = "normal"
    else:
        tier = "low"
    return score, tier


class DynamicClaimMinHeap:
    """
    Min-Heap scheduler using negative priority (-score) so highest-urgency claim pops first,
    with lazy invalidation for O(log n) priority updates and deterministic tie-breaking.
    """

    def __init__(self) -> None:
        self._heap: list[tuple[float, int, str]] = []
        self._active: dict[str, tuple[float, ClaimScheduleItem]] = {}

    def push_or_update(self, item: ClaimScheduleItem, aging_rate: float = 1.2) -> float:
        score, _ = compute_dynamic_priority(item, aging_rate_per_hour=aging_rate)
        self._active[item.claim_id] = (score, item)
        # Negative score for max-urgency extraction on a min-heap; tie-break by submitted_seq
        heapq.heappush(self._heap, (-score, item.submitted_seq, item.claim_id))
        return score

    def pop_next(self) -> tuple[ClaimScheduleItem, float] | None:
        while self._heap:
            neg_score, seq, claim_id = heapq.heappop(self._heap)
            current = self._active.get(claim_id)
            if current is None:
                continue
            cur_score, cur_item = current
            # Skip stale lazy-invalidated entry
            if abs((-neg_score) - cur_score) > 1e-6 or seq != cur_item.submitted_seq:
                continue
            del self._active[claim_id]
            return cur_item, cur_score
        return None

    def recalculate_all(self, elapsed_hours: float, aging_rate: float = 1.2) -> None:
        items = list(self._active.values())
        for _, item in items:
            item.waiting_hours += elapsed_hours
            self.push_or_update(item, aging_rate=aging_rate)

    def ordered_snapshot(self) -> list[dict[str, Any]]:
        ordered = sorted(
            self._active.values(),
            key=lambda pair: (-pair[0], pair[1].submitted_seq),
        )
        return [
            {
                "claim_id": it.claim_id,
                "priority_score": sc,
                "criticality": it.criticality,
                "waiting_hours": round(it.waiting_hours, 2),
                "evidence_readiness": round(it.evidence_readiness, 2),
            }
            for sc, it in ordered
        ]


@dataclass
class GraphNode:
    id: str
    code: str
    name: str
    is_active: bool = True
    is_accessible: bool = True
    staff_available: bool = True
    capacity: int = 100
    current_load: int = 0


@dataclass
class GraphEdge:
    from_id: str
    to_id: str
    distance_meters: float
    estimated_minutes: float
    is_open: bool = True
    is_accessible: bool = True
    staff_escort_required: bool = False


@dataclass
class RouteResult:
    feasible: bool
    mode: str
    path_ids: list[str]
    path_names: list[str]
    total_distance_meters: float
    total_estimated_minutes: float
    total_cost: float
    excluded_reasons: list[str] = field(default_factory=list)
    explanation: str = ""


class CustodyGraph:
    """Organizational custody network supporting distance-only & constraint-aware Dijkstra."""

    def __init__(self) -> None:
        self.nodes: dict[str, GraphNode] = {}
        self.adj: dict[str, list[GraphEdge]] = {}

    def add_node(self, node: GraphNode) -> None:
        self.nodes[node.id] = node
        self.adj.setdefault(node.id, [])

    def add_edge(self, edge: GraphEdge, bidirectional: bool = True) -> None:
        self.adj.setdefault(edge.from_id, []).append(edge)
        if bidirectional:
            rev = GraphEdge(
                from_id=edge.to_id,
                to_id=edge.from_id,
                distance_meters=edge.distance_meters,
                estimated_minutes=edge.estimated_minutes,
                is_open=edge.is_open,
                is_accessible=edge.is_accessible,
                staff_escort_required=edge.staff_escort_required,
            )
            self.adj.setdefault(edge.to_id, []).append(rev)

    def shortest_path(
        self,
        start_id: str,
        end_id: str,
        *,
        constraint_aware: bool = True,
        require_accessible: bool = False,
        banned_edges: set[tuple[str, str]] | None = None,
    ) -> RouteResult:
        mode = "constraint_aware" if constraint_aware else "distance_only"
        if start_id not in self.nodes or end_id not in self.nodes:
            return RouteResult(
                feasible=False,
                mode=mode,
                path_ids=[],
                path_names=[],
                total_distance_meters=0.0,
                total_estimated_minutes=0.0,
                total_cost=0.0,
                explanation="Start or destination node does not exist in custody graph.",
            )

        excluded: list[str] = []
        if constraint_aware:
            dest = self.nodes[end_id]
            if not dest.is_active:
                return RouteResult(
                    feasible=False,
                    mode=mode,
                    path_ids=[],
                    path_names=[],
                    total_distance_meters=0.0,
                    total_estimated_minutes=0.0,
                    total_cost=0.0,
                    excluded_reasons=[f"Destination '{dest.name}' is closed/inactive."],
                    explanation=f"Destination '{dest.name}' is currently inactive.",
                )
            if dest.current_load >= dest.capacity:
                return RouteResult(
                    feasible=False,
                    mode=mode,
                    path_ids=[],
                    path_names=[],
                    total_distance_meters=0.0,
                    total_estimated_minutes=0.0,
                    total_cost=0.0,
                    excluded_reasons=[f"Destination '{dest.name}' is at full storage capacity."],
                    explanation=f"Destination '{dest.name}' has no remaining storage capacity.",
                )

        dist: dict[str, float] = {start_id: 0.0}
        prev: dict[str, str | None] = {start_id: None}
        edge_used: dict[str, GraphEdge] = {}
        pq: list[tuple[float, str]] = [(0.0, start_id)]

        while pq:
            cur_cost, u = heapq.heappop(pq)
            if cur_cost > dist.get(u, float("inf")):
                continue
            if u == end_id:
                break

            for e in self.adj.get(u, []):
                if banned_edges and (u, e.to_id) in banned_edges:
                    continue
                nxt = self.nodes.get(e.to_id)
                if not nxt:
                    continue
                if constraint_aware:
                    if not e.is_open:
                        excluded.append(f"Closed corridor {self.nodes[u].code}->{nxt.code}")
                        continue
                    if not nxt.is_active:
                        excluded.append(f"Inactive node {nxt.code}")
                        continue
                    if not nxt.staff_available and e.to_id == end_id:
                        excluded.append(f"No staff available at {nxt.code}")
                        continue
                    if require_accessible and (not e.is_accessible or not nxt.is_accessible):
                        excluded.append(f"Non-accessible segment {self.nodes[u].code}->{nxt.code}")
                        continue

                weight = (
                    e.distance_meters + (e.estimated_minutes * 15.0) + (25.0 if e.staff_escort_required else 0.0)
                    if constraint_aware
                    else e.distance_meters
                )
                cand = cur_cost + weight
                if cand < dist.get(e.to_id, float("inf")):
                    dist[e.to_id] = cand
                    prev[e.to_id] = u
                    edge_used[e.to_id] = e
                    heapq.heappush(pq, (cand, e.to_id))

        if end_id not in dist:
            return RouteResult(
                feasible=False,
                mode=mode,
                path_ids=[],
                path_names=[],
                total_distance_meters=0.0,
                total_estimated_minutes=0.0,
                total_cost=0.0,
                excluded_reasons=sorted(set(excluded))[:10],
                explanation="No feasible custody route satisfies all active operational constraints.",
            )

        path_ids: list[str] = []
        cur: str | None = end_id
        total_m = 0.0
        total_min = 0.0
        while cur is not None:
            path_ids.append(cur)
            if cur in edge_used:
                total_m += edge_used[cur].distance_meters
                total_min += edge_used[cur].estimated_minutes
            cur = prev.get(cur)
        path_ids.reverse()
        path_names = [self.nodes[nid].name for nid in path_ids]

        return RouteResult(
            feasible=True,
            mode=mode,
            path_ids=path_ids,
            path_names=path_names,
            total_distance_meters=round(total_m, 2),
            total_estimated_minutes=round(total_min, 2),
            total_cost=round(dist[end_id], 2),
            excluded_reasons=sorted(set(excluded))[:10],
            explanation=f"Computed {mode} path across {len(path_ids)} location(s): {' -> '.join(path_names)}.",
        )
