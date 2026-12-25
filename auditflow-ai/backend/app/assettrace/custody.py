import hashlib
import hmac
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.assettrace import AssetStatus, ClaimStatus, CustodyCheckpoint, CustodyEvent

GENESIS_HASH = "0" * 64

ALLOWED_ASSET_TRANSITIONS: dict[str, set[str]] = {
    AssetStatus.FOUND.value: {AssetStatus.REGISTERED.value, AssetStatus.IN_CUSTODY.value},
    AssetStatus.REGISTERED.value: {AssetStatus.IN_CUSTODY.value, AssetStatus.RETURN_AUTHORIZED.value},
    AssetStatus.IN_CUSTODY.value: {AssetStatus.IN_CUSTODY.value, AssetStatus.RETURN_AUTHORIZED.value, AssetStatus.CLOSED.value},
    AssetStatus.RETURN_AUTHORIZED.value: {AssetStatus.RETURNED.value, AssetStatus.IN_CUSTODY.value},
    AssetStatus.RETURNED.value: {AssetStatus.CLOSED.value},
    AssetStatus.CLOSED.value: set(),
}

ALLOWED_CLAIM_TRANSITIONS: dict[str, set[str]] = {
    ClaimStatus.SUBMITTED.value: {
        ClaimStatus.UNDER_REVIEW.value,
        ClaimStatus.EVIDENCE_REQUIRED.value,
        ClaimStatus.APPROVED.value,
        ClaimStatus.REJECTED.value,
        ClaimStatus.ESCALATED.value,
    },
    ClaimStatus.UNDER_REVIEW.value: {
        ClaimStatus.EVIDENCE_REQUIRED.value,
        ClaimStatus.APPROVED.value,
        ClaimStatus.REJECTED.value,
        ClaimStatus.ESCALATED.value,
    },
    ClaimStatus.EVIDENCE_REQUIRED.value: {
        ClaimStatus.UNDER_REVIEW.value,
        ClaimStatus.APPROVED.value,
        ClaimStatus.REJECTED.value,
        ClaimStatus.ESCALATED.value,
    },
    ClaimStatus.ESCALATED.value: {
        ClaimStatus.UNDER_REVIEW.value,
        ClaimStatus.APPROVED.value,
        ClaimStatus.REJECTED.value,
    },
    ClaimStatus.APPROVED.value: {ClaimStatus.REJECTED.value},  # revocation before handover
    ClaimStatus.REJECTED.value: {ClaimStatus.UNDER_REVIEW.value},  # appeal
}


def compute_canonical_event_hash(
    *,
    asset_id: str,
    sequence_num: int,
    event_type: str,
    actor_user_id: str | None,
    previous_status: str | None,
    new_status: str | None,
    previous_location_id: str | None,
    new_location_id: str | None,
    notes: str | None,
    event_timestamp: str,
    prev_event_hash: str,
) -> str:
    payload = {
        "asset_id": asset_id,
        "sequence_num": sequence_num,
        "event_type": event_type,
        "actor_user_id": actor_user_id or "",
        "previous_status": previous_status or "",
        "new_status": new_status or "",
        "previous_location_id": previous_location_id or "",
        "new_location_id": new_location_id or "",
        "notes": notes or "",
        "event_timestamp": event_timestamp,
        "prev_event_hash": prev_event_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def sign_checkpoint(asset_id: str, last_sequence_num: int, last_event_hash: str) -> str:
    secret = get_settings().SECRET_KEY.encode("utf-8")
    msg = f"{asset_id}|{last_sequence_num}|{last_event_hash}".encode()
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def append_custody_event(
    db: Session,
    *,
    organization_id: str,
    asset_id: str,
    event_type: str,
    actor_user_id: str | None,
    previous_status: str | None,
    new_status: str | None,
    previous_location_id: str | None,
    new_location_id: str | None,
    notes: str | None = None,
) -> CustodyEvent:
    last = (
        db.query(CustodyEvent)
        .filter(CustodyEvent.asset_id == asset_id)
        .order_by(CustodyEvent.sequence_num.desc())
        .first()
    )
    seq = (last.sequence_num + 1) if last else 1
    prev_hash = last.event_hash if last else GENESIS_HASH
    ts = datetime.now(UTC).isoformat()

    event_hash = compute_canonical_event_hash(
        asset_id=asset_id,
        sequence_num=seq,
        event_type=event_type,
        actor_user_id=actor_user_id,
        previous_status=previous_status,
        new_status=new_status,
        previous_location_id=previous_location_id,
        new_location_id=new_location_id,
        notes=notes,
        event_timestamp=ts,
        prev_event_hash=prev_hash,
    )
    ev = CustodyEvent(
        organization_id=organization_id,
        asset_id=asset_id,
        sequence_num=seq,
        event_type=event_type,
        actor_user_id=actor_user_id,
        previous_status=previous_status,
        new_status=new_status,
        previous_location_id=previous_location_id,
        new_location_id=new_location_id,
        notes=notes,
        event_timestamp=ts,
        prev_event_hash=prev_hash,
        event_hash=event_hash,
    )
    db.add(ev)

    sig = sign_checkpoint(asset_id, seq, event_hash)
    db.add(
        CustodyCheckpoint(
            organization_id=organization_id,
            asset_id=asset_id,
            last_sequence_num=seq,
            last_event_hash=event_hash,
            checkpoint_signature=sig,
            verified_ok=True,
        )
    )
    return ev


def verify_custody_chain(
    events: list[CustodyEvent],
    latest_checkpoint: CustodyCheckpoint | None = None,
) -> dict[str, Any]:
    """Verify hash linkage, canonical SHA-256 recomputation, sequence continuity, and HMAC checkpoint."""
    anomalies: list[str] = []
    expected_prev = GENESIS_HASH
    expected_seq = 1

    ordered = sorted(events, key=lambda e: e.sequence_num)
    for ev in ordered:
        if ev.sequence_num != expected_seq:
            anomalies.append(f"Sequence gap/reorder: expected #{expected_seq}, got #{ev.sequence_num}")
        if ev.prev_event_hash != expected_prev:
            anomalies.append(f"Broken hash link at sequence #{ev.sequence_num}")
        recomputed = compute_canonical_event_hash(
            asset_id=ev.asset_id,
            sequence_num=ev.sequence_num,
            event_type=ev.event_type,
            actor_user_id=ev.actor_user_id,
            previous_status=ev.previous_status,
            new_status=ev.new_status,
            previous_location_id=ev.previous_location_id,
            new_location_id=ev.new_location_id,
            notes=ev.notes,
            event_timestamp=ev.event_timestamp,
            prev_event_hash=ev.prev_event_hash,
        )
        if recomputed != ev.event_hash:
            anomalies.append(f"Event payload hash mismatch at sequence #{ev.sequence_num}")
        expected_prev = ev.event_hash
        expected_seq = ev.sequence_num + 1

    checkpoint_ok = True
    if latest_checkpoint:
        expected_sig = sign_checkpoint(
            latest_checkpoint.asset_id,
            latest_checkpoint.last_sequence_num,
            latest_checkpoint.last_event_hash,
        )
        if not hmac.compare_digest(expected_sig, latest_checkpoint.checkpoint_signature):
            checkpoint_ok = False
            anomalies.append("Protected HMAC checkpoint signature mismatch.")
        if ordered:
            last_ev = ordered[-1]
            if (
                last_ev.sequence_num != latest_checkpoint.last_sequence_num
                or last_ev.event_hash != latest_checkpoint.last_event_hash
            ):
                checkpoint_ok = False
                anomalies.append("Ledger head does not match protected checkpoint (possible history rewrite or deletion).")

    return {
        "valid": len(anomalies) == 0,
        "event_count": len(ordered),
        "checkpoint_verified": checkpoint_ok,
        "anomalies": anomalies,
    }
