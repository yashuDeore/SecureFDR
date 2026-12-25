# Architecture

A modular monolith: one FastAPI process and one PostgreSQL database.

```
request -> RequestContext (ID, headers, safe 500) -> CORS -> TrustedHost -> RateLimit -> BodyLimit
        -> route: Pydantic schema + require(permission)
        -> scope()/get_scoped() limits rows to the caller's institution
        -> service: change + audit entry in one transaction
```

| Folder in `backend/app` | Holds |
|---|---|
| `api` | Routes: input, permission, output schema |
| `services` | Business rules and transactions, audit chain, security events |
| `security` | Password hashing, tokens, permissions, tenancy helpers |
| `models`, `schemas` | Database tables; request and response shapes |
| `middleware`, `core` | HTTP protections; settings, database, errors |

The website in `frontend` is a React single-page app. In development Vite forwards `/api` to the API, so
the browser sees one origin. Folders: `pages`, `layouts`, `components`, `hooks`, `context`, `services`, `utils`.

## Decisions

- **The website hides what a role cannot use, but only for convenience.** The API checks every request.
- **Vite 7, not 8.** Smart App Control blocks Vite 8's native bundler on the development machine.

- **The role is not in the access token.** Role, permissions, account state and session are read from
  the database on each request. That costs a few queries and makes revocation immediate.
- **Two status columns.** The 14 statuses describe two things. `verification_status` runs from draft to
  verified or rejected; `admin_status` runs from active to closed and may only be set once verified.
  CHECK constraints enforce this.
- **Receipt numbers are unique per institution, not globally.** A global constraint would reveal to one
  institution that another had registered a receipt. Officers will see duplicates as discrepancies.
- **Approval needs three accounts.** The institution enters the FDR, an officer claims and decides it, and
  the simulated bank confirms it. Approval requires a matching bank reply for the *current* submission;
  rejection never does. No real bank is contacted.
- **The deposit status is set at approval** from the maturity date (90 days or less is "expiring soon").
  A regular check then moves it forward, see below.
- **A renewal creates a new FDR.** Approval marks the old deposit "renewed" and creates a draft with the new
  details, linked by `fdr_renewals.new_fdr_id`. The draft needs its own receipt and the full verification, so
  a renewal cannot bring in unverified money.
- **One open request per deposit.** Asking for a renewal or release moves the deposit to a state that allows
  no other request. A refusal returns it to the state its maturity date implies.
- **Release and refund only record a decision.** SecureFDR never moves money.
- **A regular check runs inside the API**, at start and every 10 minutes (`services/checks.py`). It moves deposits to
  "expiring soon" and "matured", and sends reminders 90, 30 and 7 days before maturity and on the day. It only runs
  while the API runs, and catches up at the next start. Each FDR has its own transaction and row lock.
- **Notices cannot repeat.** `(user_id, dedupe_key)` is unique, so repeated or parallel checks add nothing.
- **Document reading only advises.** `services/read_worker.py` turns a file into lines of text in a separate
  process, `services/receipt_text.py` finds eight fields with fixed patterns, and the comparison with the form is
  computed on each request. It never changes a status. Only the found fields are stored, not the full text.
- **PyMuPDF is pinned to 1.28.2**, the last release without a large set of AI dependencies. Watch for security
  fixes to the 1.x line. It is licensed under AGPL-3.0, which matters if this project is ever distributed or
  hosted commercially. PaddleOCR has no build for Python 3.14, so OCR uses Tesseract.
- **Super admins cannot verify FDRs or decide releases.** Whoever controls accounts should not also
  control money decisions.
- **`pg8000` instead of `psycopg`.** Windows Smart App Control blocked psycopg's DLL on the development
  machine. pg8000 is pure Python. It raises no `IntegrityError`, so errors are classified by SQLSTATE.
- **Session changes lock the user row first.** This stops a token refresh from outliving a revocation
  that runs at the same moment.

- **Only `services/workflow.py` changes an FDR's status**, using a fixed table of allowed moves and a row
  lock. No request schema contains a status field.
- **The public demo is one container.** `deploy/Dockerfile` lets the API serve the website, because free hosts give one
  small program and no lasting disk. Receipts then live in `document_files` and disappear with their document's row.
- **Drafts are hidden from officers.** An FDR can be edited while it is a draft or after rejection.

## Tables

`users`, `roles`, `permissions`, `role_permissions`, `institutions`, `institution_users`,
`refresh_tokens`, `fdr_records`, `fdr_documents`, `fdr_verifications`, `bank_checks`, `fdr_renewals`,
`release_requests`, `notifications`, `audit_logs`, `security_events`,
`password_resets`, `system_settings`, `user_mfa`, `mfa_backup_codes`, `document_files`.

## API so far

| Route | Permission |
|---|---|
| `POST /api/auth/login`, `/refresh`, `/logout` | Public |
| `POST /api/auth/forgot-password`, `/reset-password` | Public, 5 per minute per IP |
| `GET /api/auth/me`, `POST /api/auth/change-password` | Signed in |
| `GET /api/auth/mfa`, `POST /mfa/setup`, `/enable`, `/disable`, `/backup-codes` | Signed in, own account only |
| `GET /api/institutions`, `/{id}` | `institution:read_own` (own only) or `institution:read_all` |
| `POST /api/institutions` | `institution:manage` |
| `PUT /api/institutions/{id}` | `institution:update_own` (contact details) or `institution:manage` |
| `GET /api/users`, `/{id}`, `GET /api/roles` | `user:manage` |
| `POST /api/users`, `PUT /api/users/{id}/role` | `role:assign` |
| `PATCH /api/users/{id}`, `POST /unlock`, `/reset-password`, `/mfa-off` | `user:manage` |
| `GET /api/audit-logs`, `/verify` | `audit:read` |
| `GET /api/security/events` | `security:read` |
| `GET /api/fdr`, `/{id}`, `/{id}/documents`, `GET /api/documents/{id}/download` | `fdr:read_own` or `fdr:read_all` |
| `POST /api/fdr`, `PUT /{id}`, `POST /{id}/submit`, `POST /{id}/documents` | `fdr:create` (own institution) |
| `DELETE /api/documents/{id}` | `fdr:create`, only while the FDR is a draft |
| `GET /api/verifications/pending`, `GET /api/fdr/{id}/review` | `fdr:verify` |
| `POST /api/fdr/{id}/review`, `/bank-check`, `/verify`, `/reject` | `fdr:verify`; all but the first only for the assigned reviewer |
| `GET /api/fdr/{id}/decisions` | `fdr:read_own` or `fdr:read_all` |
| `GET /api/bank-checks`, `POST /api/bank-checks/{id}/answer` | `bank:simulate_check` (simulated) |
| `GET /api/fdr/{id}/comparison` | `fdr:read_own` or `fdr:read_all` |
| `POST /api/documents/{id}/read` | `fdr:create` (own institution) or `fdr:verify` |
| `GET /api/renewals`, `/releases` | `fdr:read_own` or `fdr:read_all` |
| `POST /api/fdr/{id}/renewal`, `POST /api/renewals/{id}/decision` | `renewal:request` (own institution), `renewal:decide` |
| `POST /api/fdr/{id}/release-request`, `POST /api/releases/{id}/decision` | `release:request` (own institution), `release:decide` |
| `GET /api/notifications`, `/unread-count`, `POST /read-all`, `/{id}/read` | Signed in, own notices only |
| `GET /api/reports/fdr`, `/reports/fdr.csv` | `fdr:read_own` (own figures) or `report:read_all` |
| `GET /api/security/summary` | `security:read` |
| `GET /api/settings`, `PUT` | `settings:manage` |
| `GET /api/dashboard/summary`, `/analytics` | `fdr:read_own` (own figures) or `fdr:read_all` |
| `GET /api/health` | Public |

Request and response details are in the generated OpenAPI page at `/docs` (disabled in production).
