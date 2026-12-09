from io import BytesIO

from reportlab.pdfgen import canvas


def _make_pdf_bytes(lines: list[str]) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf)
    y = 760
    for line in lines:
        c.drawString(50, y, line)
        y -= 20
    c.save()
    return buf.getvalue()


def _register_and_login(client, email: str, org_name: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Test Admin",
            "organization_name": org_name,
            "country_code": "IN",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


def test_end_to_end_api_workflow_and_org_isolation(client):
    token_a = _register_and_login(client, "admin_a@example.com", "Org Alpha")
    token_b = _register_and_login(client, "admin_b@example.com", "Org Beta")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Unauthenticated access rejected
    assert client.get("/api/v1/shipments").status_code == 401

    # Create shipment in Org A
    sh_res = client.post(
        "/api/v1/shipments",
        headers=headers_a,
        json={
            "reference_number": "DEMO-001",
            "direction": "import",
            "exporter_name": "HansTech GmbH",
            "importer_name": "Bharat Precision Imports Pvt Ltd",
            "origin_country": "Germany",
            "destination_country": "India",
            "shipment_date": "2026-11-18",
        },
    )
    assert sh_res.status_code == 201
    shipment_id = sh_res.json()["id"]

    # Cross-org isolation check: Org B cannot access Org A shipment
    assert client.get(f"/api/v1/shipments/{shipment_id}", headers=headers_b).status_code == 404

    # Invalid file upload rejected (executable disguised)
    bad_upload = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        headers=headers_a,
        files={"file": ("malware.pdf", b"MZ\x90\x00notapdf", "application/pdf")},
    )
    assert bad_upload.status_code == 415

    # Upload Commercial Invoice, Packing List, B/L, CoO for DEMO-001
    inv_bytes = _make_pdf_bytes(
        [
            "COMMERCIAL INVOICE",
            "Invoice Number: INV-DEMO-001",
            "Invoice Date: 2026-11-15",
            "Country of Origin: Germany",
            "Quantity: 1000 units",
            "HS Code: 84821090",
        ]
    )
    pl_bytes = _make_pdf_bytes(
        [
            "PACKING LIST",
            "Quantity: 950 units",
            "Gross Weight: 1050 kg",
            "Net Weight: 1000 kg",
            "Container Number: MSCU1234567",
        ]
    )
    bl_bytes = _make_pdf_bytes(
        [
            "BILL OF LADING",
            "B/L Number: BL-9981",
            "Shipment Date: 2026-11-18",
            "Gross Weight: 1050 kg",
            "Container Number: MSCU1234567",
        ]
    )
    coo_bytes = _make_pdf_bytes(
        [
            "CERTIFICATE OF ORIGIN",
            "Country of Origin: Vietnam",
            "Expiry Date: 2027-11-14",
        ]
    )

    doc_ids = {}
    for dtype, fname, raw in [
        ("commercial_invoice", "invoice.pdf", inv_bytes),
        ("packing_list", "packing.pdf", pl_bytes),
        ("bill_of_lading", "bl.pdf", bl_bytes),
        ("certificate_of_origin", "coo.pdf", coo_bytes),
    ]:
        up = client.post(
            f"/api/v1/shipments/{shipment_id}/documents?sync_process=true",
            headers=headers_a,
            data={"document_type": dtype},
            files={"file": (fname, raw, "application/pdf")},
        )
        assert up.status_code == 201, up.text
        doc_ids[dtype] = up.json()["id"]

    # Duplicate upload rejected
    dup = client.post(
        f"/api/v1/shipments/{shipment_id}/documents?sync_process=true",
        headers=headers_a,
        data={"document_type": "commercial_invoice"},
        files={"file": ("invoice_dup.pdf", inv_bytes, "application/pdf")},
    )
    assert dup.status_code == 409

    # Run verification -> expect FAIL (R2 & R3)
    ver_res = client.post(f"/api/v1/shipments/{shipment_id}/verify", headers=headers_a)
    assert ver_res.status_code == 200
    assert ver_res.json()["overall_result"] == "FAIL"

    findings_res = client.get(f"/api/v1/findings?shipment_id={shipment_id}", headers=headers_a)
    assert findings_res.status_code == 200
    codes = {f["rule_code"] for f in findings_res.json()["items"]}
    assert "R2" in codes and "R3" in codes

    # Upload corrected Packing List (1000 units) and CoO (Germany) -> preserves v1 & creates v2
    corr_pl = _make_pdf_bytes(
        [
            "PACKING LIST",
            "Quantity: 1000 units",
            "Gross Weight: 1050 kg",
            "Net Weight: 1000 kg",
            "Container Number: MSCU1234567",
        ]
    )
    up_v2 = client.post(
        f"/api/v1/documents/{doc_ids['packing_list']}/versions?reverify=true",
        headers=headers_a,
        data={"correction_note": "Fixed quantity to 1000 units"},
        files={"file": ("packing_v2.pdf", corr_pl, "application/pdf")},
    )
    assert up_v2.status_code == 200
    assert up_v2.json()["current_version_number"] == 2
    assert len(up_v2.json()["versions"]) == 2

    # Generate PDF, CSV, JSON reports and download
    for fmt in ("pdf", "csv", "json"):
        rep = client.post(f"/api/v1/shipments/{shipment_id}/reports?format={fmt}", headers=headers_a)
        assert rep.status_code == 200
        dl = client.get(rep.json()["download_url"], headers=headers_a)
        assert dl.status_code == 200
        assert len(dl.content) > 50
        # Org B cannot download Org A report
        assert client.get(rep.json()["download_url"], headers=headers_b).status_code == 404

    # Dashboard & Research endpoints
    dash = client.get("/api/v1/dashboard/summary", headers=headers_a)
    assert dash.status_code == 200
    assert dash.json()["metrics"]["total_shipments"] >= 1

    bench = client.post("/api/v1/research/run", headers=headers_a)
    assert bench.status_code == 200
    assert bench.json()["results"]["approaches"]["proposed_c_hybrid"]["metrics"]["f1_score"] == 1.0
