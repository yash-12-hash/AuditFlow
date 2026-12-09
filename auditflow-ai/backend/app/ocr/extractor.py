import logging
import shutil
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
import numpy as np
from PIL import Image, ImageOps

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_rapidocr_instance: Any = None


def _get_rapidocr():
    global _rapidocr_instance
    if _rapidocr_instance is None:
        from rapidocr_onnxruntime import RapidOCR

        _rapidocr_instance = RapidOCR()
    return _rapidocr_instance


class DocumentExtractionError(Exception):
    """Raised when a document cannot be parsed or exceeds safety limits."""


@dataclass
class ExtractedPageData:
    page_number: int
    width: float
    height: float
    raw_text: str
    extraction_source: str  # native_pdf, tesseract_ocr, rapidocr
    ocr_quality_score: float | None
    word_boxes: list[dict[str, Any]]


def _run_ocr_on_image(img: Image.Image) -> tuple[str, list[dict[str, Any]], str, float | None]:
    """Run OCR on a PIL Image using Tesseract if available, else RapidOCR."""
    gray = ImageOps.grayscale(img)
    tesseract_bin = shutil.which("tesseract")
    if tesseract_bin:
        try:
            import pytesseract

            data = pytesseract.image_to_data(gray, output_type=pytesseract.Output.DICT)
            words = []
            boxes: list[dict[str, Any]] = []
            confs: list[float] = []
            n = len(data["text"])
            for i in range(n):
                txt = (data["text"][i] or "").strip()
                if not txt:
                    continue
                conf_raw = float(data["conf"][i]) if str(data["conf"][i]) != "-1" else 0.0
                if conf_raw >= 0:
                    confs.append(conf_raw / 100.0)
                x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
                words.append(txt)
                boxes.append(
                    {
                        "text": txt,
                        "bbox": [float(x), float(y), float(x + w), float(y + h)],
                    }
                )
            avg_conf = round(sum(confs) / len(confs), 3) if confs else None
            return " ".join(words), boxes, "tesseract_ocr", avg_conf
        except Exception as exc:
            logger.warning("Tesseract OCR failed, falling back to RapidOCR: %s", exc)

    # Pure-Python local ONNX OCR fallback
    try:
        ocr = _get_rapidocr()
        rgb = img.convert("RGB")
        arr = np.array(rgb)
        result, _ = ocr(arr)
        if not result:
            return "", [], "rapidocr", 0.0
        lines: list[str] = []
        boxes = []
        scores: list[float] = []
        for item in result:
            poly, text, score = item[0], str(item[1]).strip(), float(item[2])
            if not text:
                continue
            xs = [float(p[0]) for p in poly]
            ys = [float(p[1]) for p in poly]
            lines.append(text)
            scores.append(score)
            boxes.append(
                {
                    "text": text,
                    "bbox": [min(xs), min(ys), max(xs), max(ys)],
                }
            )
        avg_score = round(sum(scores) / len(scores), 3) if scores else 0.0
        return "\n".join(lines), boxes, "rapidocr", avg_score
    except Exception as exc:
        logger.error("OCR engine failed: %s", exc)
        return "", [], "ocr_failed", 0.0


def extract_document_pages(file_path: Path, mime_type: str) -> list[ExtractedPageData]:
    """Extract text and word bounding boxes from PDF or image files."""
    settings = get_settings()

    if mime_type == "application/pdf":
        try:
            doc = fitz.open(str(file_path))
        except Exception as exc:
            raise DocumentExtractionError(f"Corrupted or unreadable PDF file: {exc}") from exc

        try:
            if doc.is_encrypted:
                raise DocumentExtractionError(
                    "Password-protected PDFs cannot be processed without decryption."
                )
            if doc.page_count == 0:
                raise DocumentExtractionError("PDF contains zero pages.")
            if doc.page_count > settings.MAX_PDF_PAGES:
                raise DocumentExtractionError(
                    f"PDF has {doc.page_count} pages, exceeding the limit of {settings.MAX_PDF_PAGES}."
                )

            pages: list[ExtractedPageData] = []
            for idx in range(doc.page_count):
                page = doc[idx]
                rect = page.rect
                raw_text = (page.get_text("text") or "").strip()
                word_tuples = page.get_text("words") or []

                if len(raw_text) >= 25 and len(word_tuples) >= 4:
                    boxes = [
                        {
                            "text": str(w[4]),
                            "bbox": [
                                round(float(w[0]), 2),
                                round(float(w[1]), 2),
                                round(float(w[2]), 2),
                                round(float(w[3]), 2),
                            ],
                        }
                        for w in word_tuples[:1500]
                    ]
                    pages.append(
                        ExtractedPageData(
                            page_number=idx + 1,
                            width=float(rect.width),
                            height=float(rect.height),
                            raw_text=raw_text,
                            extraction_source="native_pdf",
                            ocr_quality_score=None,
                            word_boxes=boxes,
                        )
                    )
                else:
                    # Scanned page: render at 200 DPI and run OCR
                    pix = page.get_pixmap(dpi=200)
                    img = Image.open(BytesIO(pix.tobytes("png")))
                    ocr_text, ocr_boxes, source, quality = _run_ocr_on_image(img)
                    pages.append(
                        ExtractedPageData(
                            page_number=idx + 1,
                            width=float(img.width),
                            height=float(img.height),
                            raw_text=ocr_text,
                            extraction_source=source,
                            ocr_quality_score=quality,
                            word_boxes=ocr_boxes[:1500],
                        )
                    )
            return pages
        finally:
            doc.close()

    # Image file (PNG, JPEG, TIFF)
    try:
        img = Image.open(str(file_path))
        img.load()
    except Exception as exc:
        raise DocumentExtractionError(f"Corrupted or unreadable image file: {exc}") from exc

    ocr_text, ocr_boxes, source, quality = _run_ocr_on_image(img)
    return [
        ExtractedPageData(
            page_number=1,
            width=float(img.width),
            height=float(img.height),
            raw_text=ocr_text,
            extraction_source=source,
            ocr_quality_score=quality,
            word_boxes=ocr_boxes[:1500],
        )
    ]
