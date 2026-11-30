"""Validation of uploaded supporting documents.

The client-supplied content type and extension are never trusted: the file type
is decided from its leading bytes, and only PDF/PNG/JPEG are accepted.
"""

import hashlib
import re
from dataclasses import dataclass

from fastapi import HTTPException, UploadFile

MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
MAX_DOCUMENTS = 5

_SIGNATURES: list[tuple[bytes, str, str]] = [
    (b"%PDF-", "application/pdf", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
]


@dataclass
class ValidDocument:
    filename: str
    content_type: str
    size: int
    sha256: str
    data: bytes


def safe_filename(raw: str | None, extension: str) -> str:
    base = (raw or "document").replace("\\", "/").rsplit("/", 1)[-1]
    stem = re.sub(r"[^A-Za-z0-9._ -]", "_", base.rsplit(".", 1)[0]).strip(" .-_")[:80]
    return f"{stem or 'document'}.{extension}"


def read_document(upload: UploadFile) -> ValidDocument:
    data = upload.file.read(MAX_DOCUMENT_BYTES + 1)
    if not data:
        raise HTTPException(422, "Uploaded document is empty")
    if len(data) > MAX_DOCUMENT_BYTES:
        raise HTTPException(
            413, f"Each document must be at most {MAX_DOCUMENT_BYTES // (1024 * 1024)} MB"
        )
    for magic, content_type, extension in _SIGNATURES:
        if data.startswith(magic):
            return ValidDocument(
                filename=safe_filename(upload.filename, extension),
                content_type=content_type,
                size=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                data=data,
            )
    raise HTTPException(422, "Documents must be PDF, PNG or JPEG files")


def read_documents(uploads: list[UploadFile]) -> list[ValidDocument]:
    uploads = [u for u in uploads if u.filename]
    if not uploads:
        raise HTTPException(422, "Upload at least one supporting document")
    if len(uploads) > MAX_DOCUMENTS:
        raise HTTPException(422, f"Upload at most {MAX_DOCUMENTS} documents")
    return [read_document(u) for u in uploads]
