# SecureFDR

A web application where colleges submit their fixed deposit receipts (FDRs) as security deposits, and officers
verify, renew and release them. It is built as an application security project: each protection is
documented with the threat it answers and a test case you can repeat.

**[Open the live demo](https://securefdr.onrender.com)** (it sleeps when nobody uses it, so the first visit can take a
minute; signing in needs a demo account)

**React · FastAPI · PostgreSQL · 304 automated server tests**

> Portfolio project based on the AICTE problem statement "Streamline of Security Deposit/FDR Portal". It is not
> affiliated with AICTE or any bank. Every bank check is simulated, and all names and figures shown are invented.

![Dashboard with the value of current deposits, a chart of upcoming maturities and deposits by status](docs/images/dashboard.jpg)

## What it does

| Role | Can do |
|---|---|
| Institution | Submit deposits with their receipts, follow their status, ask for renewal or release |
| Verification officer | Review receipts, ask the bank, approve or reject, decide on renewals and releases |
| Bank desk (simulated) | Confirm whether a receipt's details match |
| Super administrator | Manage institutions, users and settings; watch security events and the audit log |

The application reads a PDF receipt and points out differences from the form. It never decides: a person does.

![Comparison of the form and the receipt, with a different deposit amount highlighted](docs/images/document-comparison.jpg)

## Security highlights

- **One college cannot reach another's data.** Every query is limited to the caller's institution. Another
  college's deposit returns the same 404 as one that does not exist, and raises an alert.
- **Sessions can be revoked at once.** Short-lived access tokens stay in memory. Refresh tokens work once, and
  reusing one ends the session.
- **Nobody approves their own work.** The person who entered a deposit cannot verify it, and whoever asks for a
  renewal or release cannot decide on it.
- **Uploads are private.** Type and content must agree, files get random names, and each download is
  checked, logged and compared with its SHA-256 hash.
- **The audit log shows tampering.** Entries form an HMAC chain, and the database refuses edits.
- **Two-step sign-in.** Codes from an authenticator app (RFC 6238) work once, their secrets are encrypted in the
  database, and a password reset does not skip the second step. One setting makes it compulsory for staff.
- **Password reset gives nothing away.** The reply is the same for every address, and links work once.

The full list of threats, controls and code locations is in [Security design](docs/SECURITY.md).

![Security monitoring with alerts per day and the most frequent alerts](docs/images/security-monitoring.jpg)

![Audit log after a check for tampering found no changes](docs/images/audit-log.jpg)

## Security testing

- [44 test cases](docs/SECURITY_TESTING.md), each with steps, the secure result and the fix if it fails
- [A lab](docs/LAB.md) for attacking your own copy: IDOR, broken access control, mass assignment, forged tokens
  and password guessing
- [Assessment report](docs/VAPT_REPORT.md), in progress: 1 of 5 manual attacks recorded so far
- [Results of automated tests and browser runs](docs/TEST_RESULTS.md), including what was not tested

## Architecture

```mermaid
flowchart LR
    B[Browser<br>React] -->|HTTPS in production| A[API<br>FastAPI]
    A --> D[(PostgreSQL)]
    A --> S[Private document storage]
    A --> R[Separate process<br>reads PDFs]
    A -.->|optional| M[Mail server]
```

One API with separate modules for routes, rules, permissions and data. The reasons behind the main decisions are
in [Architecture](docs/ARCHITECTURE.md).

## Run it on Windows

Follow [Set up SecureFDR](docs/SETUP.md) once. After that, one command starts everything and opens
http://localhost:5173:

```powershell
.\start.cmd
```

To try an upload, use the fictional receipt `samples/sample-fdr-receipt.pdf`.

## Put a demo online

[Deployment](docs/DEPLOYMENT.md) explains a free setup with Render and Neon.

## Known limits

- The virus check on uploads is a prototype, not a real scanner.
- Reading photos and scans needs Tesseract and has not been tested with it.
- Email has not been sent through a real mail server.
- The Docker Compose setup for one computer has never been started. The single container for the online demo has.
- Institutions choose whether to use two-step sign-in. The website has no automated tests yet.

More are listed in [Security design](docs/SECURITY.md#known-limits).
