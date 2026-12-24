import uuid
from datetime import date
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy import or_, select

from app.models import FdrRecord
from app.models.enums import AdminStatus, VerificationStatus
from app.schemas.common import Page, PageParams, Search, contains
from app.schemas.fdr import DocumentComparison, DocumentOut, FdrInput, FdrOut
from app.security.dependencies import Db, Principal, require
from app.security.permissions import P
from app.services import fdr as service
from app.services import reading

router = APIRouter(prefix="/api", tags=["FDR"])

Reader = Annotated[Principal, Depends(require(P.FDR_READ_OWN, P.FDR_READ_ALL))]
Owner = Annotated[Principal, Depends(require(P.FDR_CREATE))]
OwnerOrOfficer = Annotated[Principal, Depends(require(P.FDR_CREATE, P.FDR_VERIFY))]


@router.post("/fdr", response_model=FdrOut, status_code=201)
def create_fdr(body: FdrInput, principal: Owner, db: Db):
    """Creates a draft for the caller's own institution."""
    return service.create(db, principal, body)


@router.get("/fdr", response_model=Page[FdrOut])
def list_fdrs(principal: Reader, db: Db, paging: Annotated[PageParams, Depends()], search: Search = None,
              verification_status: VerificationStatus | None = None, admin_status: AdminStatus | None = None,
              institution_id: uuid.UUID | None = None, matures_before: date | None = None):
    stmt = service.visible(select(FdrRecord), principal)
    if search:
        like = contains(search)
        stmt = stmt.where(or_(FdrRecord.bank_name.ilike(like), FdrRecord.branch.ilike(like),
                              FdrRecord.reference_number.ilike(like)))
    for column, value in ((FdrRecord.verification_status, verification_status),
                          (FdrRecord.admin_status, admin_status), (FdrRecord.institution_id, institution_id)):
        if value is not None:
            stmt = stmt.where(column == value)
    if matures_before:
        stmt = stmt.where(FdrRecord.maturity_date < matures_before)
    return paging.run(db, stmt, FdrRecord.serial.desc())


@router.get("/fdr/{fdr_id}", response_model=FdrOut)
def get_fdr(fdr_id: uuid.UUID, principal: Reader, db: Db):
    return service.get(db, principal, fdr_id)


@router.put("/fdr/{fdr_id}", response_model=FdrOut)
def update_fdr(fdr_id: uuid.UUID, body: FdrInput, principal: Owner, db: Db):
    """Replaces the details. Allowed while the FDR is a draft or was rejected."""
    return service.update(db, principal, fdr_id, body)


@router.post("/fdr/{fdr_id}/submit", response_model=FdrOut)
def submit_fdr(fdr_id: uuid.UUID, principal: Owner, db: Db):
    """Sends the FDR for verification. Needs at least one document."""
    return service.submit(db, principal, fdr_id)


@router.post("/fdr/{fdr_id}/documents", response_model=DocumentOut, status_code=201)
def upload_document(fdr_id: uuid.UUID, principal: Owner, db: Db, file: Annotated[UploadFile, File()]):
    """PDF, PNG or JPEG. Checked by extension, declared type, content and a PROTOTYPE scanner."""
    return service.add_document(db, principal, fdr_id, file.filename, file.content_type, file.file.read())


@router.get("/fdr/{fdr_id}/documents", response_model=list[DocumentOut])
def list_documents(fdr_id: uuid.UUID, principal: Reader, db: Db):
    return service.documents(db, principal, fdr_id)


@router.get("/fdr/{fdr_id}/comparison", response_model=list[DocumentComparison])
def compare_documents(fdr_id: uuid.UUID, principal: Reader, db: Db):
    """What was read from each document next to what was typed. A hint, never a decision."""
    return reading.comparison(db, principal, fdr_id)


@router.post("/documents/{document_id}/read", response_model=DocumentOut)
def read_document(document_id: uuid.UUID, principal: OwnerOrOfficer, db: Db):
    """Reads the document in a separate process. Does nothing if it was already read."""
    return reading.read(db, principal, document_id)


@router.get("/documents/{document_id}/download", response_class=Response)
def download_document(document_id: uuid.UUID, principal: Reader, db: Db):
    doc, data = service.read_document(db, principal, document_id)
    # Always a download, never shown inline, so a hostile file cannot run in this origin.
    return Response(data, media_type=doc.mime_type,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(doc.original_name, safe='')}"})


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, principal: Owner, db: Db):
    """Removes a wrongly uploaded file while the FDR is still a draft."""
    service.delete_document(db, principal, document_id)
