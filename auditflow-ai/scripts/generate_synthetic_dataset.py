"""Generate synthetic trade document PDF and scanned PNG fixtures (DEMO-001 & C1-C6)."""
from pathlib import Path

from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def make_pdf(path: Path, title: str, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    _, height = A4
    y = height - 60
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, y, title)
    y -= 30
    c.setFont("Helvetica", 11)
    for line in lines:
        c.drawString(50, y, line)
        y -= 20
    c.save()


def make_scanned_png(path: Path, title: str, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (900, 700), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((40, 40), title, fill="black")
    y = 90
    for line in lines:
        draw.text((40, y), line, fill="black")
        y += 32
    img.save(str(path), format="PNG")


def generate_all_fixtures(base_dir: Path) -> None:
    # DEMO-001: Invoice qty 1000 vs Packing List qty 950; Invoice origin Germany vs CoO origin Vietnam
    demo = base_dir / "DEMO-001"
    make_pdf(
        demo / "commercial_invoice.pdf",
        "COMMERCIAL INVOICE (SYNTHETIC DEMO-001)",
        [
            "Invoice Number: INV-DEMO-001",
            "Invoice Date: 2026-11-15",
            "Shipment Reference: DEMO-001",
            "Exporter: HansTech GmbH",
            "Importer: Bharat Precision Imports Pvt Ltd",
            "Product Description: Industrial CNC Precision Bearings",
            "HS Code: 84821090",
            "Country of Origin: Germany",
            "Destination Country: India",
            "Quantity: 1000 units",
            "Unit Price: USD 25.00",
            "Total Invoice Value: 25000.00",
            "Currency: USD",
        ],
    )
    make_pdf(
        demo / "packing_list.pdf",
        "PACKING LIST (SYNTHETIC DEMO-001)",
        [
            "Shipment Reference: DEMO-001",
            "Exporter: HansTech GmbH",
            "Importer: Bharat Precision Imports Pvt Ltd",
            "Product Description: Industrial CNC Precision Bearings",
            "Quantity: 950 units",
            "Gross Weight: 1050 kg",
            "Net Weight: 1000 kg",
            "Package Count: 20",
            "Container Number: MSCU1234567",
        ],
    )
    make_pdf(
        demo / "bill_of_lading.pdf",
        "BILL OF LADING (SYNTHETIC DEMO-001)",
        [
            "B/L Number: BL-DEMO-9981",
            "Shipment Reference: DEMO-001",
            "Shipment Date: 2026-11-18",
            "Exporter: HansTech GmbH",
            "Importer: Bharat Precision Imports Pvt Ltd",
            "Port of Loading: Hamburg",
            "Port of Discharge: Nhava Sheva, India",
            "Product Description: Industrial CNC Precision Bearings",
            "Gross Weight: 1050 kg",
            "Container Number: MSCU1234567",
        ],
    )
    make_pdf(
        demo / "certificate_of_origin.pdf",
        "CERTIFICATE OF ORIGIN (SYNTHETIC DEMO-001)",
        [
            "Shipment Reference: DEMO-001",
            "Exporter: HansTech GmbH",
            "Importer: Bharat Precision Imports Pvt Ltd",
            "Country of Origin: Vietnam",
            "Issue Date: 2026-11-14",
            "Expiry Date: 2027-11-14",
        ],
    )

    # Scanned PNG fixture for OCR testing
    make_scanned_png(
        base_dir / "SCANNED-OCR" / "scanned_invoice.png",
        "COMMERCIAL INVOICE",
        [
            "Invoice Number: INV-SCAN-101",
            "Exporter: Alpha Exports Ltd",
            "Importer: Beta Imports Pvt Ltd",
            "Country of Origin: India",
            "Quantity: 500 units",
            "HS Code: 85044090",
        ],
    )


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "datasets" / "synthetic"
    generate_all_fixtures(out)
    print(f"Generated synthetic fixtures in {out}")
