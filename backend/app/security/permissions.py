"""Permission codes and the role matrix.

The database tables are what requests are checked against. This module is the
reference copy; the migrations seed the tables and a test fails if they drift.
"""
from enum import StrEnum

from app.models.enums import RoleName


class P(StrEnum):
    INSTITUTION_READ_OWN = "institution:read_own"
    INSTITUTION_UPDATE_OWN = "institution:update_own"
    INSTITUTION_READ_ALL = "institution:read_all"
    INSTITUTION_MANAGE = "institution:manage"
    FDR_CREATE = "fdr:create"
    FDR_READ_OWN = "fdr:read_own"
    FDR_READ_ALL = "fdr:read_all"
    FDR_VERIFY = "fdr:verify"
    RENEWAL_REQUEST = "renewal:request"
    RENEWAL_DECIDE = "renewal:decide"
    RELEASE_REQUEST = "release:request"
    RELEASE_DECIDE = "release:decide"
    BANK_SIMULATE = "bank:simulate_check"
    USER_MANAGE = "user:manage"
    ROLE_ASSIGN = "role:assign"
    SETTINGS_MANAGE = "settings:manage"
    REPORT_READ_ALL = "report:read_all"
    AUDIT_READ = "audit:read"
    SECURITY_READ = "security:read"


# Super admins deliberately cannot verify FDRs or decide releases: whoever controls
# accounts must not also control money decisions (separation of duties).
ROLE_PERMISSIONS: dict[RoleName, frozenset[P]] = {
    RoleName.INSTITUTION_ADMIN: frozenset({
        P.INSTITUTION_READ_OWN, P.INSTITUTION_UPDATE_OWN, P.FDR_CREATE, P.FDR_READ_OWN,
        P.RENEWAL_REQUEST, P.RELEASE_REQUEST}),
    RoleName.VERIFICATION_OFFICER: frozenset({
        P.INSTITUTION_READ_ALL, P.FDR_READ_ALL, P.FDR_VERIFY, P.RENEWAL_DECIDE,
        P.RELEASE_DECIDE, P.REPORT_READ_ALL}),
    RoleName.SUPER_ADMIN: frozenset({
        P.INSTITUTION_READ_ALL, P.INSTITUTION_MANAGE, P.FDR_READ_ALL, P.USER_MANAGE, P.ROLE_ASSIGN,
        P.SETTINGS_MANAGE, P.REPORT_READ_ALL, P.AUDIT_READ, P.SECURITY_READ}),
    RoleName.BANK_VERIFIER: frozenset({P.BANK_SIMULATE}),
}
