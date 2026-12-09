from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import correlation_id_ctx
from app.models.system import AuditEvent


def record_audit_event(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    organization_id: str | None = None,
    user_id: str | None = None,
    verification_run_id: str | None = None,
    document_version_id: str | None = None,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditEvent:
    """Append an audit event without committing (caller controls transaction)."""
    event = AuditEvent(
        organization_id=organization_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        correlation_id=correlation_id_ctx.get(),
        verification_run_id=verification_run_id,
        document_version_id=document_version_id,
        before_state=before_state,
        after_state=after_state,
        ip_address=ip_address,
    )
    db.add(event)
    return event
