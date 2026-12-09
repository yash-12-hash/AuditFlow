from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.document import Document, DocumentVersion, ExtractedField
from app.models.shipment import Shipment, ShipmentStatus
from app.models.system import OrganizationSetting
from app.models.verification import (
    Finding,
    FindingEvidence,
    FindingStatus,
    RuleResult,
    VerificationProfile,
    VerificationRun,
)
from app.reconciliation.engine import DocumentFieldSnapshot, ShipmentBundle
from app.risk.scorer import calculate_risk_score
from app.rules.engine import execute_all_rules
from app.services.audit import record_audit_event


def run_shipment_verification(
    db: Session,
    *,
    shipment: Shipment,
    user_id: str | None = None,
    profile_id: str | None = None,
) -> VerificationRun:
    """Execute cross-document reconciliation, 10 deterministic rules, and risk scoring."""
    org_setting = (
        db.query(OrganizationSetting)
        .filter(OrganizationSetting.organization_id == shipment.organization_id)
        .first()
    )

    profile = None
    if profile_id:
        profile = (
            db.query(VerificationProfile)
            .filter(
                VerificationProfile.id == profile_id,
                VerificationProfile.organization_id == shipment.organization_id,
            )
            .first()
        )
    if not profile:
        profile = (
            db.query(VerificationProfile)
            .filter(
                VerificationProfile.organization_id == shipment.organization_id,
                VerificationProfile.is_default.is_(True),
            )
            .first()
        )

    required_docs = (
        profile.required_documents
        if profile and profile.required_documents
        else ["commercial_invoice", "packing_list", "bill_of_lading", "certificate_of_origin"]
    )

    docs = (
        db.query(Document)
        .filter(
            Document.shipment_id == shipment.id,
            Document.organization_id == shipment.organization_id,
        )
        .all()
    )

    documents_by_type: dict[str, list[DocumentFieldSnapshot]] = {}
    present_types: set[str] = set()
    doc_snapshot: dict[str, dict] = {}

    for doc in docs:
        curr_ver = (
            db.query(DocumentVersion)
            .filter(
                DocumentVersion.document_id == doc.id,
                DocumentVersion.is_current.is_(True),
            )
            .first()
        )
        if not curr_ver:
            continue
        present_types.add(doc.document_type)
        doc_snapshot[doc.id] = {
            "document_type": doc.document_type,
            "version_id": curr_ver.id,
            "version_number": curr_ver.version_number,
            "sha256": curr_ver.sha256_hash,
        }
        fields = (
            db.query(ExtractedField).filter(ExtractedField.document_version_id == curr_ver.id).all()
        )
        for f in fields:
            documents_by_type.setdefault(doc.document_type, []).append(
                DocumentFieldSnapshot(
                    document_id=doc.id,
                    document_version_id=curr_ver.id,
                    document_type=doc.document_type,
                    filename=curr_ver.original_filename,
                    field_name=f.field_name,
                    raw_value=f.raw_value,
                    normalized_value=f.normalized_value,
                    unit=f.unit,
                    source_page=f.source_page,
                    bounding_box=f.bounding_box,
                    supporting_text=f.supporting_text,
                    confidence=f.confidence,
                    review_status=f.review_status,
                )
            )

    bundle = ShipmentBundle(
        shipment_id=shipment.id,
        reference_number=shipment.reference_number,
        direction=shipment.direction,
        origin_country=shipment.origin_country,
        destination_country=shipment.destination_country,
        shipment_date=shipment.shipment_date.isoformat() if shipment.shipment_date else None,
        jurisdiction=profile.jurisdiction if profile else "IN",
        required_documents=required_docs,
        quantity_tolerance_pct=org_setting.quantity_tolerance_pct if org_setting else 0.0,
        weight_tolerance_pct=org_setting.weight_tolerance_pct if org_setting else 2.0,
        documents_by_type=documents_by_type,
        present_document_types=present_types,
    )

    rule_outputs = execute_all_rules(bundle)
    risk = calculate_risk_score(rule_outputs)

    prior_runs_count = (
        db.query(VerificationRun).filter(VerificationRun.shipment_id == shipment.id).count()
    )

    vrun = VerificationRun(
        organization_id=shipment.organization_id,
        shipment_id=shipment.id,
        profile_id=profile.id if profile else None,
        initiated_by_id=user_id,
        run_number=prior_runs_count + 1,
        status="completed",
        overall_result=risk.overall_result,
        internal_review_score=risk.internal_review_score,
        score_formula_version=risk.formula_version,
        score_explanation=risk.explanation,
        document_snapshot=doc_snapshot,
        completed_at=datetime.now(UTC),
    )
    db.add(vrun)
    db.flush()

    for ro in rule_outputs:
        db.add(
            RuleResult(
                organization_id=shipment.organization_id,
                verification_run_id=vrun.id,
                rule_code=ro.rule.code,
                rule_name=ro.rule.name,
                rule_version=ro.rule.version,
                status=ro.status.value,
                severity=ro.rule.severity,
                explanation=ro.explanation,
                details=ro.details,
            )
        )
        for fd in ro.findings:
            finding = Finding(
                organization_id=shipment.organization_id,
                shipment_id=shipment.id,
                verification_run_id=vrun.id,
                rule_code=fd.rule_code,
                rule_version=fd.rule_version,
                category=fd.category,
                severity=fd.severity,
                status=FindingStatus.OPEN.value,
                title=fd.title,
                expected_value=fd.expected_value,
                observed_value=fd.observed_value,
                absolute_difference=fd.absolute_difference,
                relative_difference=fd.relative_difference,
                explanation=fd.explanation,
                suggested_action=fd.suggested_action,
            )
            db.add(finding)
            db.flush()
            for ev in fd.evidence:
                db.add(
                    FindingEvidence(
                        organization_id=shipment.organization_id,
                        finding_id=finding.id,
                        document_id=ev.document_id,
                        document_version_id=ev.document_version_id,
                        document_type=ev.document_type,
                        field_name=ev.field_name,
                        page_number=ev.page_number,
                        bounding_box=ev.bounding_box,
                        supporting_text=ev.supporting_text,
                        raw_value=ev.raw_value,
                        normalized_value=ev.normalized_value,
                    )
                )

    if risk.overall_result == "FAIL":
        shipment.status = ShipmentStatus.VERIFIED_FAILED.value
    elif risk.overall_result == "REVIEW":
        shipment.status = ShipmentStatus.PENDING_REVIEW.value
    else:
        shipment.status = ShipmentStatus.VERIFIED_PASSED.value

    record_audit_event(
        db,
        action="shipment.verified",
        entity_type="verification_run",
        entity_id=vrun.id,
        organization_id=shipment.organization_id,
        user_id=user_id,
        verification_run_id=vrun.id,
        after_state={
            "run_number": vrun.run_number,
            "overall_result": vrun.overall_result,
            "internal_review_score": vrun.internal_review_score,
        },
    )
    db.commit()
    db.refresh(vrun)
    return vrun
