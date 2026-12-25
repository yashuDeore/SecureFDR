# Test results

Only results from actual runs are recorded here.

## 26 December 2026, public home page

New home page with a header and footer, and a new logo. The production build succeeded, the unit tests passed, and the
page was viewed at 1280 and 375 pixels wide (Chromium). Signing in from it and signing out worked. The database tests
were not run again, because only the website and the way it is served changed.

## 26 December 2026, public demo online

Checked from outside against the running demo on Render with a Neon database.

| Check | Result |
|---|---|
| `deploy/Dockerfile` | Built and started by Render |
| Database over an encrypted, checked connection | Works, the health check reads from it |
| Plain HTTP | Redirected to HTTPS |
| Security headers on pages and API | Present |
| Four protected API addresses without signing in | 401 |
| `/.env`, `/docs`, `/openapi.json`, `/render.yaml` | Only the normal website page |
| Sign-in request from a foreign website | 403 |
| Forged `CF-Connecting-IP` | 403, the request does not reach the app |
| Sign-in limit with a changing `X-Forwarded-For` | Still limited (429) |

**Not tested online:** signing in, uploading and reading a receipt, and photos or scans with Tesseract.

## 26 December 2026, preparing the public demo

| Check | Result |
|---|---|
| Unit and integration tests on PostgreSQL | **304 passed**, 0 failed, in five parallel groups |
| Unit tests again after a small change to the rules for `/docs` | Passed |
| Migration `0008` up, down and up again | Passed, no difference from the models |
| `deploy/start.sh` in production mode on the development computer | Started, created the demo accounts |
| Upload, download and reading of a receipt kept in the database | Passed, nothing written to disk |
| Sign-in limit per visitor address, with forged `X-Forwarded-For` values | Refused after 10 tries, another visitor not affected |
| Browser look at sign-in, dashboard and deposit list (Chromium) | Passed |

**Not tested at this point:** building `deploy/Dockerfile`, an encrypted connection to a hosted database, and whether
Render's `CF-Connecting-IP` can be forged. These need the real services. They were checked later, see above.

## 26 December 2026, two-step sign-in required for staff

| Check | Result |
|---|---|
| Unit and integration tests on PostgreSQL | **294 passed**, 0 failed, in five parallel groups |
| Migration `0007` up, down and up again | Passed, no difference from the models |
| Production build of the website | Success |
| Manual browser run of the production build (Chromium, sample data) | Passed, see below |

Browser run: an administrator without a second step could not require it; after setting it up, the rule was saved and
shown in the audit log; an officer had to set it up before continuing and could not turn it off; an institution signed
in as before. The spacing of one link was changed after this run.

A real phone app was also used for the first time, on the developer's own copy: it was set up for an institution
account and a code from it was accepted at sign-in.

## 26 December 2026, audit log in plain words

Only the website changed. The production build succeeded. In the browser (Chromium, sample data), the audit log and
the security events showed plain names and details, and the tamper check still passed. The server tests were not run
again.

## 26 December 2026, two-step sign-in

| Check | Result |
|---|---|
| Unit and integration tests on PostgreSQL | **292 passed**. The first full run had 1 failure, a test that ran into the login rate limit itself; it was corrected and its file run again |
| Codes against the examples published in RFC 6238 | Passed |
| Migration `0006` up, down and up again | Passed, no difference from the models |
| Production build of the website | Success |
| Manual browser run of the production build (Chromium, sample data) | Passed, see below |

Browser run: turning it on with a wrong and a right code, backup codes shown once, sign-in with an app code and with a
backup code, a wrong code, the lock after five wrong codes, an administrator turning it off, 375 px. The codes were
calculated by a script in the browser.

A real phone app was tested later, see above.

## 26 December 2026, Docker setup

Docker is not installed on the development computer, so **the containers were never built or started**, and
`nginx.conf` was not loaded by nginx. Checked without Docker:

| Check | Result |
|---|---|
| `docker-compose.yml` is valid YAML, and the trusted address is the web container's | Passed |
| Uvicorn's proxy handling: address taken from the web container, forged header from elsewhere ignored | Passed |
| `npm ci` and website build from a clean copy of the committed files, on Windows | Success |

## 25 December 2026, password reset and settings

| Check | Result |
|---|---|
| Unit and integration tests on PostgreSQL | **273 passed**, 0 failed. The first run had one failure: the list of public routes did not yet name the two new ones |
| Migration `0005` down and up again | Passed, no difference from the models |
| Production build of the website | Success |
| Manual browser run of the production build (Chromium, sample data) | Passed, see below |

Browser run: the same reply for a real and an unknown address, only the real one got a message; mismatched passwords
refused; reset, old password refused, new one accepted; the used link refused; a setting changed and shown in the
audit log; the settings page hidden from an institution; 375 px.

Not tested: sending through a real mail server. Reply times were not measured.

## 24 December 2026, reports and security dashboard

| Check | Result |
|---|---|
| Unit and integration tests on PostgreSQL | **255 passed**, 0 failed, in three parallel groups |
| Production build of the website | Success |
| Manual browser run of the production build (Chromium, sample data) | Passed, see below |

Browser run: figures and chart from real failed sign-ins and refused requests (copies were spread over earlier days),
30-day view, chart as table, report by institution and by bank, contents of both CSV downloads, an institution refused
the security page, 375 px. No critical events occurred, so that colour was not seen on a bar.

Not tested: opening the CSV in Excel, and reports with thousands of receipts.

## 24 December 2026, notifications

| Check | Result |
|---|---|
| Unit tests | **60 passed**, 0 failed |
| Integration tests on PostgreSQL | **180 passed**, 0 failed |
| Migration `0004` up, down and up again | Passed, no difference from the models |
| Production build of the website | Success |
| Manual browser run of the production build (Chromium, sample data) | Passed, see below |

Browser run: a maturity reminder created when the API started, unread counts for three roles, opening a notice,
mark all as read, 375 px. Approving a release was also tried in the browser for the first time.

Defects found by the tests and fixed: a status moving backwards after a clock change stopped the whole check;
one failing record would have blocked the rest. Both now have tests.

Not tested: sending through a real mail server, and the check running for days in real time (dates were simulated).

## 24 December 2026, renewals and releases

| Check | Result |
|---|---|
| Unit tests | **60 passed**, 0 failed |
| Integration tests on PostgreSQL | **163 passed**, 0 failed |
| Migration `0003` up, down and up again | Passed, no difference from the models |
| Production build of the website | Success |
| Manual browser run of the production build (Chromium, sample data) | Passed, see below |

Browser run: renewal refused for a used receipt number, corrected and approved, new draft linked to the old
deposit; refund request refused with a reason and the deposit active again; HTML in a reason shown as text; 375 px.

Defect found and fixed: the dashboard total counted a renewed deposit and its replacement. Now covered by a test.
The changed dashboard label and hidden "days left" were built but not viewed again in the browser.

Not tested in the browser: approving a release (covered by API tests only).

## 24 December 2026, document reading

| Check | Result |
|---|---|
| Unit tests | **60 passed**, 0 failed |
| Integration tests on PostgreSQL | **138 passed**, 0 failed |
| Production build of the website | Success |
| Manual browser run of the production build (Chromium, sample data) | Passed after one fix, see below |

Browser run: an officer reads the sample receipt and sees three planted differences; they are pre-ticked when
rejecting and warned about when approving; automatic reading after an upload; HTML inside a PDF shown as text; a
damaged PDF; 375 px width.

Defect found and fixed: the result column was cut off.

Not tested: **photos and scans with a real Tesseract** (only recorded output), receipts from real banks, whose
layout may differ, and the updated Docker image.

## 24 December 2026, verification module

| Check | Result |
|---|---|
| Full API suite | **166 passed**, 0 failed, 0 skipped |
| Migration `0002` up, down and up again | Passed, no difference from the models |
| Production build of the website | Success |
| Manual browser run of the production build (Chromium, sample data) | Passed after fixes, see below |

Browser run: queue, start review, simulated bank reply "differ", reject with a reason, institution sees the
reason, corrects and resubmits, simulated reply "match", approve, history, 375 px width.

Defects found and fixed: the page went blank after "Start review" because the reviewer had not loaded yet;
the duplicate hint could hide a matching receipt number behind many matching files; the queue pushed its
last column out of view.

Not tested in the browser: taking over another officer's review, and the new error page.

## 24 December 2026, website

| Check | Result |
|---|---|
| Full API suite, now with dashboard and demo-password tests | **141 passed**, 0 failed, 0 skipped |
| Production build of the website | Success; `npm audit` reported 0 known vulnerabilities |
| Manual browser run of the production build (Chromium, sample data) | Passed after fixes, see below |

Browser run: wrong and right password, return to the requested page, start page for four roles, add and
submit an FDR, field errors, fake PDF refused, HTML in a bank name shown as text, download, create user with
temporary password, deactivate user, edit institution, own contact details, audit check, session kept after the
access token expired, browser storage empty, no sideways page scroll at 375 px.

Defects found and fixed: after sign-out, the next user was sent to the previous user's page; the audit table
pushed its result column out of view.

Not tested: other browsers, screen readers, completing the change-password form in the browser. There are no
automated frontend tests yet.

## 24 December 2026, modules 1 and 2

Windows 11, Python 3.14.10, PostgreSQL 17.12.

| Check | Result |
|---|---|
| Full suite (`python -m pytest tests`) | **138 passed**, 0 failed, 0 skipped, in 45 s |
| New in module 2: FDR workflow, tenant isolation, uploads, scanner, integrity, limits | 44 passed |
| Live HTTP check on the test database: create, upload, submit, officer download, other institution refused | As designed |
| Docker Compose, including the new document volume | **Not run** |

Defect found and fixed: the first run had 3 failures. Submitting an FDR always returned 409, because the
status was written before the submission date and a database constraint refused it.

## 24 December 2026, module 1

Windows 11, Python 3.14.10, PostgreSQL 17.12, application role without superuser rights.

| Check | Result |
|---|---|
| Full suite on PostgreSQL (`python -m pytest tests`) | **94 passed**, 0 failed, 0 skipped, in 32 s |
| - Unit: JWT attacks, Argon2id, password policy, body limits, headers, public-route list | 33 passed |
| - Authentication: lockout, rotation, reuse, logout, CSRF, rate limit, parallel guesses | 12 passed |
| - Access control: role matrix, tenant isolation, mass assignment, injection, races | 32 passed |
| - Audit and schema: append-only, tamper detection, constraints, migration up and down | 17 passed |
| Migration `0001` applied to the main database | Success |
| Demo data seeded, then seeded again | Success; the second run changed nothing |
| Live API over HTTP with demo accounts | Tenant isolation, role checks, refresh, logout and audit chain behaved as designed |
| Docker Compose | **Not run.** Docker is not installed |

These are automated tests written by the developer of the code. No vulnerability scan or independent
penetration test has been done yet.
