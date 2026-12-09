import hashlib
import uuid
from pathlib import Path

from fastapi import HTTPException, status

from app.core.config import get_settings

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/tiff",
}

MAGIC_SIGNATURES = {
    b"%PDF-": "application/pdf",
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"II*\x00": "image/tiff",
    b"MM\x00*": "image/tiff",
}


def detect_mime_from_bytes(content: bytes) -> str | None:
    for sig, mime in MAGIC_SIGNATURES.items():
        if content.startswith(sig):
            return mime
    return None


def validate_upload_bytes(content: bytes, declared_mime: str | None) -> tuple[str, str]:
    """Validate file size, magic bytes, and return (verified_mime, sha256_hex)."""
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    detected_mime = detect_mime_from_bytes(content)
    if not detected_mime or detected_mime not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported or invalid file signature. Allowed formats: PDF, PNG, JPEG, TIFF.",
        )

    if declared_mime and declared_mime != "application/octet-stream":
        normalized_declared = "image/jpeg" if declared_mime == "image/jpg" else declared_mime
        if normalized_declared != detected_mime:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"File signature ({detected_mime}) does not match declared MIME type ({declared_mime}).",
            )

    sha256_hex = hashlib.sha256(content).hexdigest()
    return detected_mime, sha256_hex


class LocalStorageService:
    """Private local storage with path traversal protection."""

    def __init__(self, base_dir: Path | None = None):
        self.base_dir = (base_dir or get_settings().storage_path).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, storage_key: str) -> Path:
        clean_key = storage_key.lstrip("/\\").replace("..", "")
        target = (self.base_dir / clean_key).resolve()
        if not str(target).startswith(str(self.base_dir)):
            raise HTTPException(status_code=400, detail="Invalid storage path.")
        return target

    def save_bytes(self, organization_id: str, subdir: str, ext: str, content: bytes) -> str:
        safe_ext = "".join(c for c in ext if c.isalnum() or c == ".")[:12]
        key = f"{organization_id}/{subdir}/{uuid.uuid4().hex}{safe_ext}"
        target = self._safe_resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return key

    def read_bytes(self, storage_key: str) -> bytes:
        target = self._safe_resolve(storage_key)
        if not target.exists():
            raise HTTPException(status_code=404, detail="Stored file not found.")
        return target.read_bytes()

    def get_path(self, storage_key: str) -> Path:
        target = self._safe_resolve(storage_key)
        if not target.exists():
            raise HTTPException(status_code=404, detail="Stored file not found.")
        return target
