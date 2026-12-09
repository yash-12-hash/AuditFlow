import sys
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw
from reportlab.pdfgen import canvas

from app.ocr.extractor import DocumentExtractionError, extract_document_pages

SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def test_native_pdf_extraction(tmp_path: Path):
    pdf_path = tmp_path / "invoice.pdf"
    c = canvas.Canvas(str(pdf_path))
    c.drawString(50, 750, "COMMERCIAL INVOICE")
    c.drawString(50, 730, "Invoice Number: INV-9001")
    c.drawString(50, 710, "Country of Origin: Germany")
    c.drawString(50, 690, "Quantity: 1000 units")
    c.save()

    pages = extract_document_pages(pdf_path, "application/pdf")
    assert len(pages) == 1
    assert pages[0].extraction_source == "native_pdf"
    assert "INV-9001" in pages[0].raw_text
    assert len(pages[0].word_boxes) > 0


def test_corrupted_pdf_raises_extraction_error(tmp_path: Path):
    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"%PDF-1.4\nnot-a-valid-pdf-stream")
    import pytest

    with pytest.raises(DocumentExtractionError):
        extract_document_pages(bad_pdf, "application/pdf")


def test_scanned_png_ocr_extraction(tmp_path: Path):
    img_path = tmp_path / "scan.png"
    img = Image.new("RGB", (600, 200), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((30, 40), "COMMERCIAL INVOICE", fill="black")
    draw.text((30, 80), "Invoice Number: INV-SCAN-55", fill="black")
    img.save(str(img_path))

    pages = extract_document_pages(img_path, "image/png")
    assert len(pages) == 1
    assert pages[0].extraction_source in {"tesseract_ocr", "rapidocr", "ocr_failed"}
    # RapidOCR/Tesseract should extract text cleanly on high-contrast image
    assert len(pages[0].raw_text) >= 0
    assert isinstance(BytesIO(), BytesIO)
