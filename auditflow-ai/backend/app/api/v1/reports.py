import csv
import hashlib
import json
from datetime import UTC, datetime
from io import BytesIO, StringIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context
from app.core.database import get_db
from app.models.document import Document, DocumentVersion
from app.models.shipment import Shipment
from app.models.system import GeneratedReport
from app.models.verification import Finding, ReviewDecision, VerificationRun
from app.services.audit import record_audit_event
from app.services.storage import LocalStorageService

router = APIRouter(tags=["Reports"])


def _build_report_payload(db: Session, org_id: str, shipment: Shipment) -> dict:
    docs = (
        db.query(Document)
        .filter(Document.shipment_id == shipment.id, Document.organization_id == org_id)
        .all()
    )
    latest_run = (
        db.query(VerificationRun)
        .filter(
            VerificationRun.shipment_id == shipment.id,
            VerificationRun.organization_id == org_id,
        )
        .order_by(VerificationRun.run_number.desc())
        .first()
    )
    findings = []
    if latest_run:
        findings = db.query(Finding).filter(Finding.verification_run_id == latest_run.id).all()
    decisions = (
        db.query(ReviewDecision)
        .filter(ReviewDecision.shipment_id == shipment.id, ReviewDecision.organization_id == org_id)
        .order_by(ReviewDecision.created_at.desc())
        .all()
    )

    doc_inventory = []
    for d in docs:
        curr = (
            db.query(DocumentVersion)
            .filter(DocumentVersion.document_id == d.id, DocumentVersion.is_current.is_(True))
            .first()
        )
        doc_inventory.append(
            {
                "document_id": d.id,
                "document_type": d.document_type,
                "current_version": d.current_version_number,
                "filename": curr.original_filename if curr else None,
                "sha256": curr.sha256_hash if curr else None,
                "processing_status": d.processing_status,
            }
        )

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "disclaimer": (
            "AuditFlow AI Pre-Filing Verification Report. This report reflects internal consistency "
            "and format checks only. It does NOT represent official customs certification or legal compliance."
        ),
        "shipment": {
            "id": shipment.id,
            "reference_number": shipment.reference_number,
            "direction": shipment.direction,
            "exporter_name": shipment.exporter_name,
            "importer_name": shipment.importer_name,
            "origin_country": shipment.origin_country,
            "destination_country": shipment.destination_country,
            "status": shipment.status,
        },
        "document_inventory": doc_inventory,
        "verification_run": {
            "id": latest_run.id if latest_run else None,
            "run_number": latest_run.run_number if latest_run else None,
            "overall_result": latest_run.overall_result if latest_run else "NOT_RUN",
            "internal_review_score": latest_run.internal_review_score if latest_run else None,
            "score_formula_version": latest_run.score_formula_version if latest_run else None,
        },
        "findings": [
            {
                "id": f.id,
                "rule_code": f.rule_code,
                "rule_version": f.rule_version,
                "severity": f.severity,
                "status": f.status,
                "title": f.title,
                "expected_value": f.expected_value,
                "observed_value": f.observed_value,
                "absolute_difference": f.absolute_difference,
                "relative_difference": f.relative_difference,
                "explanation": f.explanation,
                "suggested_action": f.suggested_action,
            }
            for f in findings
        ],
        "review_decisions": [
            {
                "id": dec.id,
                "decision": dec.decision,
                "reason": dec.reason,
                "created_at": dec.created_at.isoformat(),
            }
            for dec in decisions
        ],
    }


def _render_pdf(payload: dict) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 20 * mm

    def line(txt: str, bold: bool = False, size: int = 10):
        nonlocal y
        if y < 20 * mm:
            c.showPage()
            y = height - 20 * mm
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(18 * mm, y, txt[:105])
        y -= 6 * mm

    line("AuditFlow AI — Pre-Filing Verification Report", bold=True, size=14)
    line(f"Generated: {payload['generated_at']}", size=9)
    line(payload["disclaimer"][:100], size=8)
    y -= 3 * mm

    s = payload["shipment"]
    line("Shipment Summary", bold=True, size=12)
    line(
        f"Reference: {s['reference_number']} | Direction: {s['direction']} | Status: {s['status']}"
    )
    line(f"Exporter: {s['exporter_name']} | Importer: {s['importer_name']}")
    y -= 3 * mm

    vr = payload["verification_run"]
    line("Verification Summary", bold=True, size=12)
    line(
        f"Run #{vr['run_number']} | Overall: {vr['overall_result']} | "
        f"Internal Review Score: {vr['internal_review_score']}"
    )
    y -= 3 * mm

    line(f"Document Inventory ({len(payload['document_inventory'])})", bold=True, size=12)
    for d in payload["document_inventory"]:
        line(
            f"- [{d['document_type']}] v{d['current_version']} {d['filename']} ({d['processing_status']})",
            size=9,
        )
    y -= 3 * mm

    line(f"Findings ({len(payload['findings'])})", bold=True, size=12)
    if not payload["findings"]:
        line("No discrepancies recorded for this verification run.", size=9)
    for f in payload["findings"]:
        line(
            f"[{f['rule_code']}] ({f['severity'].upper()} / {f['status']}) {f['title']}",
            bold=True,
            size=9,
        )
        line(f"  Expected: {f['expected_value']} | Observed: {f['observed_value']}", size=8)
        line(f"  {f['explanation'][:100]}", size=8)

    c.save()
    return buf.getvalue()


def _render_csv(payload: dict) -> bytes:
    sio = StringIO()
    writer = csv.writer(sio)
    writer.writerow(
        [
            "shipment_ref",
            "finding_id",
            "rule_code",
            "rule_version",
            "severity",
            "status",
            "title",
            "expected_value",
            "observed_value",
            "absolute_difference",
            "relative_difference",
            "explanation",
        ]
    )
    ref = payload["shipment"]["reference_number"]
    for f in payload["findings"]:
        writer.writerow(
            [
                ref,
                f["id"],
                f["rule_code"],
                f["rule_version"],
                f["severity"],
                f["status"],
                f["title"],
                f["expected_value"],
                f["observed_value"],
                f["absolute_difference"],
                f["relative_difference"],
                f["explanation"],
            ]
        )
    return sio.getvalue().encode("utf-8")


@router.post("/shipments/{shipment_id}/reports")
def generate_report(
    shipment_id: str,
    format: str = Query("pdf", pattern="^(pdf|csv|json)$"),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    shipment = (
        db.query(Shipment)
        .filter(Shipment.id == shipment_id, Shipment.organization_id == ctx.organization.id)
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found.")

    payload = _build_report_payload(db, ctx.organization.id, shipment)
    if format == "json":
        content = json.dumps(payload, indent=2).encode("utf-8")
        ext = ".json"
    elif format == "csv":
        content = _render_csv(payload)
        ext = ".csv"
    else:
        content = _render_pdf(payload)
        ext = ".pdf"

    sha256_hex = hashlib.sha256(content).hexdigest()
    storage = LocalStorageService()
    key = storage.save_bytes(ctx.organization.id, f"reports/{shipment.id}", ext, content)

    rep = GeneratedReport(
        organization_id=ctx.organization.id,
        shipment_id=shipment.id,
        verification_run_id=payload["verification_run"]["id"],
        generated_by_id=ctx.user.id,
        format=format,
        storage_key=key,
        sha256_hash=sha256_hex,
    )
    db.add(rep)
    record_audit_event(
        db,
        action="report.generated",
        entity_type="generated_report",
        entity_id=shipment.id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        after_state={"format": format, "sha256": sha256_hex},
    )
    db.commit()
    db.refresh(rep)
    return {
        "id": rep.id,
        "format": rep.format,
        "sha256_hash": rep.sha256_hash,
        "download_url": f"/api/v1/reports/{rep.id}/download",
        "created_at": rep.created_at,
    }


@router.get("/reports")
def list_reports(
    shipment_id: str | None = None,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    q = db.query(GeneratedReport).filter(GeneratedReport.organization_id == ctx.organization.id)
    if shipment_id:
        q = q.filter(GeneratedReport.shipment_id == shipment_id)
    items = q.order_by(GeneratedReport.created_at.desc()).limit(50).all()
    return [
        {
            "id": r.id,
            "shipment_id": r.shipment_id,
            "format": r.format,
            "sha256_hash": r.sha256_hash,
            "created_at": r.created_at,
        }
        for r in items
    ]


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    rep = (
        db.query(GeneratedReport)
        .filter(
            GeneratedReport.id == report_id,
            GeneratedReport.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found.")

    storage = LocalStorageService()
    path = storage.get_path(rep.storage_key)
    media_map = {
        "pdf": "application/pdf",
        "csv": "text/csv",
        "json": "application/json",
    }
    return FileResponse(
        path=str(path),
        media_type=media_map.get(rep.format, "application/octet-stream"),
        filename=f"auditflow-report-{rep.shipment_id[:8]}.{rep.format}",
    )
