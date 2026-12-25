# Security design

Covers what is implemented now.

| Threat | Control | Code (`backend/app`) |
|---|---|---|
| Stolen password database | Argon2id, 64 MiB, 3 passes; rehash when parameters change | `security/passwords.py` |
| Password guessing | 5 failures lock the account for 15 minutes (both adjustable); 10 logins per minute per IP | `services/auth.py`, `middleware/http.py` |
| Account enumeration | Same reply for unknown, locked, disabled and wrong password; dummy hash evens out timing | `services/auth.py` |
| Stolen password | Optional second step: codes from an authenticator app, each accepted once, within 30 seconds of its time | `services/mfa.py`, `security/totp.py` |
| Guessing the code | Wrong codes count towards the same lock as wrong passwords; a correct password alone does not reset the count, and neither does a password reset | `services/auth.py` |
| Stolen database and two-step sign-in | App secrets encrypted with AES-256-GCM and bound to their user; backup codes stored as keyed hashes; the key is only in `.env` | `security/totp.py` |
| Borrowed browser changes the second step | Setup asks for the password; turning it off or making new backup codes needs password and code | `services/mfa_setup.py` |
| Staff without a second step | When required, the API refuses staff everything except setting it up, also in open sessions, and they cannot turn it off; an administrator must use it before requiring it | `security/dependencies.py`, `services/system.py` |
| Accounts revealed by "forgot password" | Same reply for every address; the account is looked up after the reply is sent; one email per account every 2 minutes | `services/auth.py` |
| Stolen or guessed reset link | 384-bit random token stored only as a hash; works once, for 30 minutes; a newer link, password change, deactivation or role change cancels it; the token follows a `#`, so it stays out of server logs | `services/auth.py` |
| Reset link pointing to another site | The address comes from the configuration, never from the request | `services/auth.py` |
| Protections switched off in the settings | Limits checked by the API and by database constraints; each change is audited with old and new values | `services/system.py`, migration `0005` |
| Forged JWT | HS256 only; issuer, audience, type and expiry required | `security/tokens.py` |
| Stolen refresh token | HttpOnly, SameSite=Strict cookie; single use; reuse ends the session; stored as a hash | `services/auth.py` |
| CSRF on cookie routes | SameSite=Strict plus an Origin check | `api/auth.py` |
| BOLA / IDOR | Queries limited to the caller's institution; another tenant's object returns the same 404 as a missing one | `security/dependencies.py` |
| Broken function-level authorization | `require(permission)` on each route; a test lists every public route | `security/dependencies.py` |
| Privilege escalation | Nobody changes their own role or status; the last super admin cannot be removed | `services/users.py` |
| Mass assignment | Unknown fields rejected; separate create, update and role schemas | `schemas/` |
| SQL injection | SQLAlchemy bound parameters; LIKE wildcards escaped | `api/`, `schemas/common.py` |
| Data exposure | Response schemas; validation errors omit input; generic 500 with a request ID | `core/errors.py` |
| Resource exhaustion | 1 MiB body limit, page size limit, rate limits, 15 s statement timeout, hashing cap | `middleware/http.py` |
| Malicious upload | Extension, declared type and content must agree; 10 MB limit; 20 uploads per minute per IP; **prototype** scanner | `security/files.py` |
| Large uploads by strangers | The larger body limit applies only with a genuine access token | `middleware/http.py` |
| Path traversal | Random stored names; the client's file name is only a label | `security/files.py` |
| Public document links | No static files; each download checks the FDR's institution and is audited | `services/fdr.py` |
| Altered documents | SHA-256 checked on each download; a mismatch raises a critical event | `services/fdr.py` |
| Status tampering | Server-side transition table; no status field in any request | `services/workflow.py` |
| Self-approval | The account that entered an FDR can neither review it nor answer its bank check, even after a role change; a database constraint stops an officer answering their own request | `services/verification.py`, migration `0002` |
| Self-approved renewal or release | The requester and the account that entered the FDR cannot decide, even after a role change; the database refuses a decision by the requester | `services/requests.py`, migration `0003` |
| Reading another user's notices | Every query filters on the signed-in user; another user's notice returns 404 | `api/notifications.py` |
| Leaking details by email | Notices carry the FDR code, institution name and dates, never amounts or receipt numbers; mail uses STARTTLS with certificate checks and is off by default | `services/notifications.py` |
| Formula injection through a CSV report | Cells that start like a formula get a leading apostrophe; each download is audited with its filters and limited to 10,000 rows | `services/reports.py` |
| Changing an FDR after the bank confirmed it | FDRs are locked during review; a bank reply counts only for the submission it was asked about | `services/verification.py` |
| Conflicting decisions | Row lock plus the transition table: one of several simultaneous decisions wins | `services/verification.py` |
| Excess data for the bank role | The bank desk returns lookup details only, without documents or officer names | `schemas/verification.py` |
| Hostile file attacks the parser | Files are parsed in a separate process with a 25 s limit and an environment without secrets; at most two at once; 5 pages | `services/reading.py`, `read_worker.py` |
| Text in a document steering a decision | Fixed patterns only, no AI model; results are hints and a person decides | `services/receipt_text.py` |
| Token theft by script | Access token kept in memory only; refresh token in an HttpOnly cookie; nothing in browser storage | `frontend/src/services/api.js` |
| Cross-site scripting | React escapes all output; production builds add a Content-Security-Policy without inline scripts | `frontend/vite.config.js` |
| Audit tampering | Append-only trigger plus an HMAC hash chain | `services/audit.py`, migration `0001` |

## Known limits

- **The scanner is a prototype, not antivirus.** It matches the EICAR string and active content in
  uncompressed PDF data. Content in compressed streams is missed. Use ClamAV or similar in production.
- **The document reader is isolated, not sandboxed.** It runs as the same system user, so an exploited parser
  could still read files such as `.env`, and it has no memory limit. Production should run it in its own
  container without network access.
- **Stored documents are not encrypted** by the application. Rely on disk encryption for now. With
  `DOCUMENT_STORAGE=database`, anyone who can read the database can read the receipts.
- **Rate limits live in memory.** They reset on restart and are per process. Run one API process, or
  move them to a shared store. Behind Docker's port mapping, all clients can share one IP.
- **Forwarded addresses are believed only from the web container** in `docker-compose.yml`. Behind any other
  proxy, set `--forwarded-allow-ips` to that proxy's address only. `CLIENT_IP_HEADER` is for hosts whose own proxy
  always overwrites that header; anywhere else it would let clients forge their address.
- **Lockout can be abused** to lock someone else out for a while. A super admin can unlock the account.
- **The audit chain cannot show that its newest entries were deleted.** Store `head_hash` elsewhere
  regularly and compare. Anyone holding both the database and `AUDIT_HMAC_KEY` can rebuild the chain.
- **The application role owns its tables**, so it could drop the audit trigger. Production should run
  migrations as a separate owner role.
- **Changing `AUDIT_HMAC_KEY` invalidates existing entries.** There is no key rotation yet.
- **Two-step sign-in is optional until a super administrator requires it for staff**, and always optional for
  institutions. Without it, anyone who can read a user's email can reset that user's password and sign in.
- **Someone with a staff member's password can set up the second step first**, if that person has not done so yet.
  Setting it up ends other sessions and is recorded.
- **Two-step sign-in does not stop live phishing.** A fake site can pass on a code within its 30 seconds.
  Passkeys would prevent that.
- **Changing `MFA_KEY` makes stored app secrets unreadable**, and those users cannot sign in until an administrator
  turns their second step off. There is no key rotation yet.
- **A development copy without a mail server writes reset links to the `outbox` folder** in plain text. Production
  never does this; without a mail server it sends nothing.
- Two refreshes at once with the same cookie look like token theft and end the session. The website
  prevents this with a lock shared between tabs; other API clients must do the same.
- The CSP is a meta tag, which cannot set `frame-ancestors`. `frontend/nginx.conf`, and the API when it serves
  the website, send that rule and
  `X-Frame-Options: DENY` as headers; any other web server must do the same.
- **The Docker setup uses HTTP** and listens only on this computer. A real deployment needs HTTPS in front,
  `APP_ENV=production` and `COOKIE_SECURE=true`.
