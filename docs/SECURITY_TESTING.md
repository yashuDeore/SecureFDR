# Security testing guide

For testing your own local copy only. These are test cases, not findings. Test the
production build (`npm run build`, `npm run preview`) for XSS, because only it has the CSP.

**Setup.** Start the API, then proxy Postman or a browser through Burp or ZAP to `http://localhost:8000`.
Import `http://localhost:8000/openapi.json` to load every route. The login limit is 10 per minute per IP:
raise `RATE_LIMIT_LOGIN` in `.env` for scans, but test the default as well.

| # | Objective | Steps | Expected secure behaviour | If it fails |
|---|---|---|---|---|
| 1 | IDOR / BOLA | As Pune admin, request `GET` and `PUT /api/institutions/{Chennai id}` | 404, same as a random UUID; a `high` event `access.cross_tenant` | Load the object through `get_scoped()` |
| 2 | Function-level access | As each role, call `GET /api/users`, `POST /api/institutions`, `GET /api/audit-logs` | 403 except super admin; event `access.function_denied` | Add `require(...)` to the route |
| 3 | SQL injection | `?search=' OR '1'='1`; run Burp Intruder or a ZAP scan on query parameters | Payload is searched as text; no 500, no delay | Remove any string-built SQL |
| 4 | Mass assignment | Add `"role":"super_admin"`, `"is_active":true` or `"id"` to a `PATCH` or `PUT` | 422 for unknown fields; 403 for restricted ones | Keep `extra="forbid"`; split schemas |
| 5 | Privilege escalation | As super admin, change your own role; as others, call `PUT /api/users/{id}/role` | 403 | Check `_not_self` and the permission |
| 6 | JWT weaknesses | In JWT Editor: `alg: none`, changed `sub`, brute-force the key, expired token | 401 every time; `token.invalid` event for bad tokens | Pin algorithms; use a long random key |
| 7 | Session handling | Capture a refresh cookie, refresh once, replay the old cookie | 401, then the newest token also fails; `critical` event | Check `used_at` handling |
| 8 | Logout | Save an access token, log out, reuse it | 401 | Check the live-session query |
| 9 | Brute force | 5 wrong passwords, then the right one | 401 with an unchanged message | Check lockout counting |
| 10 | Enumeration | Compare body, length and timing for a known and an unknown email | No useful difference before lockout | Keep the dummy hash and one message |
| 11 | Rate limiting | Send 12 logins in a minute, varying `X-Forwarded-For` | 429 from the 11th, with `Retry-After` | Use `--no-proxy-headers` |
| 12 | Information exposure | Malformed JSON, `%00`, huge page sizes, wrong types | 4xx without stack traces or your input | Check `core/errors.py` |
| 13 | CORS / CSRF | Send `Origin: https://evil.example` to `/api/auth/refresh` | 403, no `Access-Control-Allow-Origin` | Check `CORS_ORIGINS` |
| 14 | Audit integrity | As the database owner, disable the trigger and edit a row; run `python -m app.cli verify-audit` | `valid=False` with the row's ID | Check the digest covers all fields |
| 15 | Insecure upload | Upload PHP or HTML renamed to `.pdf`; change `Content-Type` in Burp; use a PDF with `/JavaScript`; use the EICAR string | 422; event `document.rejected` | Check `security/files.py` |
| 16 | Path traversal | Set the upload `filename` to `../../x.pdf`; request `/storage/...` | Stored under a random name; 404 | Keep generated names |
| 17 | Document IDOR | As Chennai admin, download a Pune document by its ID | 404; `access.cross_tenant` event | Load documents through their FDR |
| 18 | Workflow bypass | Edit after submission; submit twice; add `"verification_status":"verified"` | 409, 409 and 422 | Use `workflow.py` only |
| 19 | Business rules | Negative, zero or huge amounts; maturity before issue; same receipt twice | 422, or 409 for the duplicate | Check `schemas/fdr.py` |
| 20 | Stored XSS | Save `<img src=x onerror=alert(1)>` as a bank name or a user's name; open it as another role | Shown as plain text | Never use `dangerouslySetInnerHTML` |
| 21 | Token storage | In developer tools, check local storage, session storage and `document.cookie` | All empty; the cookie is marked HttpOnly | Check `services/api.js` |
| 22 | Hidden pages | As Pune admin, open `/users` and `/audit-logs` directly | A refusal page, and 403 from the API | Check `require()` on the route |
| 23 | Approval bypass | As officer, call `POST /api/fdr/{id}/verify` before starting a review, then without a matching bank reply | 409 `not_under_review`, then 409 `bank_check_required` | Check `services/verification.py` |
| 24 | Stale confirmation | Get a matching reply, reject, change the amount as the institution, resubmit, start a review, approve | 409 `bank_check_required` | Compare `submission_at` |
| 25 | Wrong role | Call verify, reject and bank-check answer as each other role | 403 and a security event | Check `require()` on the route |
| 26 | Decision race | Send verify and reject at the same time | One 200, the rest 409, one saved decision | Lock the FDR row first |
| 27 | Hostile document text | Upload a PDF whose bank name is `<img src=x onerror=alert(1)>` and read it | Shown as plain text | Never use `dangerouslySetInnerHTML` |
| 28 | Reading another tenant's file | As another institution, call `POST /api/documents/{id}/read` and `GET /api/fdr/{id}/comparison` | 404 and a security event | Go through `services/fdr.py: get` |
| 29 | Parser abuse | Upload a damaged, password-protected or very complex PDF and read it | "Could not be read" within 25 s; the API keeps answering | Check `services/reading.py` |
| 30 | Self-approved release | As institution admin, call `POST /api/releases/{id}/decision` on your own request | 403 and a security event | Check `require()` on the route |
| 31 | Double request | Send a renewal and a release for one deposit at the same time | One 201, the rest 409 | Lock the FDR row first |
| 32 | Another tenant's requests | As another institution, open `GET /api/renewals?fdr_id=...` and request a release for that FDR | Empty list, then 404 | Go through `visible()` and `get()` |
| 33 | Another user's notice | Copy a notice id from one account and call `POST /api/notifications/{id}/read` as another | 404, and the notice stays unread | Filter on the signed-in user |
| 34 | CSV formula injection | Add an FDR with the bank name `=1+1`, download the report and open it in Excel | The cell shows the text `'=1+1`, not 2 | Neutralise the first character in `_cell()` |
| 35 | Report on another tenant | As an institution, call `GET /api/reports/fdr.csv?institution_id=` with another institution's id | A file with headings only | Go through `visible()` |
| 36 | Accounts revealed by password reset | Send `POST /api/auth/forgot-password` with a real and an unknown address; compare status, body and time | No difference | Do the work after the reply |
| 37 | Reset link used twice | Reset a password, then open the same link again | 400 `invalid_link` and a security event | Delete the link when it is used |
| 38 | Reset link poisoning | Send test 36 with a changed `Host` or `X-Forwarded-Host` header and read the email | The link still points to the configured address | Build links from the configuration |
| 39 | Switching off the lockout | As super admin, `PUT /api/settings` with `login_max_failures` 1000; repeat valid values as an officer | 422, then 403 | Range checks and `require()` |
| 40 | Skipping the second step | With two-step sign-in on, sign in with the password only, and look for a token or cookie in the reply | 401 `code_required`, no token, no cookie | Issue nothing before the code is checked |
| 41 | Code used twice | Send the same valid code in two sign-ins, one after the other and at the same time | One succeeds, the other gets `invalid_code` | Store the last accepted time step under a row lock |
| 42 | Guessing codes | Send wrong codes with the right password, with password-only requests in between | The account locks after 5 wrong codes | Do not reset the counter until the code is right |
| 43 | Password reset as a way around | Lock the account with wrong codes, reset the password by email, sign in | Still locked, then a code is still asked for | Leave the lock and the second step in place |
| 44 | Skipping the staff rule | Require two-step sign-in for staff, then call `GET /api/fdr` as an officer who has not set it up | 403 `two_step_required` | Check in `ready_principal()`, not only on the website |

For each test, record the date, version, request, response, result and evidence. Only call something a
vulnerability, or fixed, when your own test shows it.
