from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from app.core.clock import today
from app.schemas.reports import Report, SecuritySummary
from app.security.dependencies import Db, Principal, require
from app.security.permissions import P
from app.services import reports
from app.services.reports import ReportFilter

router = APIRouter(prefix="/api", tags=["Reports"])
# Institutions get the same reports, limited to their own FDRs by visible().
Reader = Annotated[Principal, Depends(require(P.FDR_READ_OWN, P.REPORT_READ_ALL))]
Filter = Annotated[ReportFilter, Depends()]


@router.get("/reports/fdr", response_model=Report)
def fdr_report(principal: Reader, db: Db, chosen: Filter, by: Literal["institution", "bank"] = "institution"):
    return reports.grouped(db, principal, by, chosen)


@router.get("/reports/fdr.csv", response_class=Response)
def fdr_csv(principal: Reader, db: Db, chosen: Filter):
    return Response(reports.export(db, principal, chosen), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="fdr-report-{today()}.csv"'})


@router.get("/security/summary", response_model=SecuritySummary)
def security_summary(_: Annotated[Principal, Depends(require(P.SECURITY_READ))], db: Db,
                     days: Annotated[int, Query(ge=1, le=90)] = 7):
    return reports.security(db, days)
