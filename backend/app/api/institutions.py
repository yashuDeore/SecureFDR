import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select

from app.core.errors import ApiError, conflict
from app.models import Institution
from app.models.enums import Severity
from app.schemas.common import Page, PageParams, Search, contains
from app.schemas.identity import INSTITUTION_RESTRICTED, InstitutionCreate, InstitutionOut, InstitutionUpdate
from app.security.dependencies import Db, Principal, get_scoped, require, scope
from app.security.permissions import P
from app.services import audit, security_events

router = APIRouter(prefix="/api/institutions", tags=["Institutions"])

Reader = Annotated[Principal, Depends(require(P.INSTITUTION_READ_OWN, P.INSTITUTION_READ_ALL))]
Editor = Annotated[Principal, Depends(require(P.INSTITUTION_UPDATE_OWN, P.INSTITUTION_MANAGE))]
Manager = Annotated[Principal, Depends(require(P.INSTITUTION_MANAGE))]


@router.get("", response_model=Page[InstitutionOut])
def list_institutions(principal: Reader, db: Db, paging: Annotated[PageParams, Depends()],
                      search: Search = None, is_active: bool | None = None):
    stmt = scope(select(Institution), principal, Institution.id, P.INSTITUTION_READ_ALL)
    if search:
        stmt = stmt.where(or_(Institution.name.ilike(contains(search)), Institution.aicte_code.ilike(contains(search))))
    if is_active is not None:
        stmt = stmt.where(Institution.is_active == is_active)
    return paging.run(db, stmt, Institution.name, Institution.id)


@router.post("", response_model=InstitutionOut, status_code=201)
def create_institution(body: InstitutionCreate, principal: Manager, db: Db):
    code = body.aicte_code.upper()
    if db.scalar(select(Institution.id).where(Institution.aicte_code == code)):
        raise conflict("An institution with this AICTE code already exists")
    row = Institution(**body.model_dump(exclude={"aicte_code"}), aicte_code=code)
    db.add(row)
    db.flush()
    audit.record(db, "institution.create", actor=principal.user, target=("institutions", row.id),
                 detail={"aicte_code": code})
    db.commit()
    return row


@router.get("/{institution_id}", response_model=InstitutionOut)
def get_institution(institution_id: uuid.UUID, principal: Reader, db: Db):
    return get_scoped(db, Institution, institution_id, principal, Institution.id, P.INSTITUTION_READ_ALL)


@router.put("/{institution_id}", response_model=InstitutionOut)
def update_institution(institution_id: uuid.UUID, body: InstitutionUpdate, principal: Editor, db: Db):
    row = get_scoped(db, Institution, institution_id, principal, Institution.id, P.INSTITUTION_MANAGE)
    restricted = body.model_fields_set & INSTITUTION_RESTRICTED
    if restricted and not principal.can(P.INSTITUTION_MANAGE):
        security_events.record_denial(principal.user, "access.restricted_field", Severity.MEDIUM,
                                      target=("institutions", row.id), detail={"fields": sorted(restricted)})
        raise ApiError(403, "forbidden", "Only AICTE administrators can change: " + ", ".join(sorted(restricted)))
    changes = body.model_dump(exclude_unset=True)
    for name, value in changes.items():
        setattr(row, name, value)
    db.flush()
    audit.record(db, "institution.update", actor=principal.user, target=("institutions", row.id),
                 detail={"fields": sorted(changes), **({"is_active": body.is_active} if "is_active" in changes else {})})
    db.commit()
    db.refresh(row)
    return row
