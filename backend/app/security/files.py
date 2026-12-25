"""Upload validation, the prototype scanner and private storage."""
import hashlib
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.context import clean
from app.core.errors import ApiError
from app.models import DocumentFile

ALLOWED = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
SCAN_ENGINE = "prototype-pattern-scanner"

_EICAR = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"
_PDF_ACTIVE = re.compile(rb"/(JavaScript|JS|Launch|EmbeddedFiles?|RichMedia|XFA|OpenAction\s*<<[^>]*/S\s*/URI)\b")


@dataclass(frozen=True)
class CheckedFile:
    name: str
    mime: str
    sha256: str


def _refuse(code: str, message: str) -> ApiError:
    return ApiError(422, code, message)


def _detect(data: bytes) -> str | None:
    """Type according to the content itself: start marker plus end marker."""
    if data.startswith(b"%PDF-") and b"%%EOF" in data[-2048:]:
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") and b"IEND" in data[-64:]:
        return "image/png"
    if data.startswith(b"\xff\xd8\xff") and b"\xff\xd9" in data[-1024:]:
        return "image/jpeg"
    return None


def check(filename: str | None, declared_mime: str | None, data: bytes) -> CheckedFile:
    """Extension, declared type and content must all agree."""
    if not data:
        raise _refuse("empty_file", "The file is empty")
    if len(data) > settings.max_upload_bytes:
        raise ApiError(413, "file_too_large", f"Files may be at most {settings.max_upload_bytes // 1048576} MB")
    # The client's name is only a label. It never becomes part of a path.
    name = clean(re.split(r"[\\/]", filename or "")[-1].strip(), 1000) or ""
    stem, ext = os.path.splitext(name)
    expected = ALLOWED.get(ext.lower())
    if not expected or not stem:
        raise _refuse("file_type_not_allowed", "Upload a PDF, PNG or JPEG file")
    if declared_mime != expected or _detect(data) != expected:
        raise _refuse("file_type_mismatch", "The file content does not match its type")
    return CheckedFile(stem[:200] + ext.lower(), expected, hashlib.sha256(data).hexdigest())


def scan(data: bytes, mime: str) -> str | None:
    """PROTOTYPE, not antivirus. Returns why the file is refused, or None.

    It finds the EICAR test string and active content in the uncompressed parts of a PDF.
    Content inside compressed streams is not seen. A real deployment needs an engine such as ClamAV.
    """
    if _EICAR in data:
        return "eicar_test_signature"
    # PDF names may hide letters as #xx, for example /J#61vaScript.
    if mime == "application/pdf" and _PDF_ACTIVE.search(
            re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m[1], 16)]), data)):
        return "pdf_active_content"
    return None


def _path(stored_name: str) -> Path:
    # Names are generated here, but the check means a tampered database row cannot reach other files.
    if not re.fullmatch(r"[0-9a-f]{32}", stored_name):
        raise ValueError("invalid stored name")
    return settings.storage_dir / stored_name


def _in_database() -> bool:
    return settings.document_storage == "database"


def store(db: Session, data: bytes) -> str:
    name = uuid.uuid4().hex
    if _in_database():
        db.add(DocumentFile(stored_name=name, content=data))
        return name
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    with _path(name).open("xb") as f:
        f.write(data)
    return name


def load(db: Session, stored_name: str, sha256: str) -> bytes | None:
    """Return the content, or None when it is missing or no longer matches its recorded hash."""
    if _in_database():
        data = db.scalar(select(DocumentFile.content).where(DocumentFile.stored_name == stored_name))
        if data is None:
            return None
    else:
        try:
            data = _path(stored_name).read_bytes()
        except (OSError, ValueError):
            return None
    return data if hashlib.sha256(data).hexdigest() == sha256 else None


def remove(stored_name: str) -> None:
    if _in_database():  # goes with its document's row, or with the rollback
        return
    _path(stored_name).unlink(missing_ok=True)
