# SecureFDR

Secure Security Deposit and Fixed Deposit Receipt management. A portfolio project based on the
AICTE problem statement "Streamline of Security Deposit/FDR Portal". It is **not** affiliated with
AICTE or any bank, and every bank check in it is simulated.

## Status

| Module | State |
|---|---|
| 1. Backend foundation, schema, authentication, RBAC, audit log | Built and tested on PostgreSQL. See [test results](docs/TEST_RESULTS.md) |
| 2. FDR records, submission workflow, secure document upload | Built and tested on PostgreSQL |
| 3. Verification queue, approve/reject, simulated bank check, document reading | Built and tested on PostgreSQL. Reading photos and scans needs Tesseract and has not been tested with it |
| 4. Renewals, releases, notifications | Built and tested on PostgreSQL. Email copies are optional and have only been tested against a stand-in mail server |
| 5. React frontend | Built for the finished modules: sign-in, dashboard, FDRs, documents, verification queue, bank checks, renewals, releases, notifications, reports, institutions, users, security monitoring, audit log, settings, password reset, profile |
| 6. Security charts, reports, settings, full VAPT guide | Security dashboard, CSV reports, settings and password reset built and tested; reset emails have not been sent through a real mail server. The full guide is not finished |

## Quick start (Windows)

With PostgreSQL and Node.js installed and `create_db.py` already run once (see below), start everything with:

```powershell
.\start.cmd
```

It opens http://localhost:5173. Press Ctrl+C in its window to stop. Its Python environment is kept in
`%USERPROFILE%\.securefdr-venv`.

To try an upload, use `samples/sample-fdr-receipt.pdf` (fictional). PDFs with real text are read without extra
software. Photos and scans also need [Tesseract](https://github.com/tesseract-ocr/tesseract); without it the
page asks the officer to compare by eye.

To practise attacking your own copy, run `security-lab.cmd` and follow [the lab](docs/LAB.md). Record your results in
[the report](docs/VAPT_REPORT.md).

**Forgot password without a mail server:** a development copy saves the message as a text file in the `outbox`
folder. Open the newest file and copy its link into the browser. Delete old files when you are done.

## Set up step by step (Windows, PowerShell)

You need Python 3.14, PostgreSQL 16 or later and Node.js 22.12 or later. Run everything from `backend`.

```powershell
winget install --id PostgreSQL.PostgreSQL.17 --interactive
```

Choose a superuser password in the installer and keep port 5432. Then:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python scripts\generate_env.py
.\.venv\Scripts\python scripts\create_db.py
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m app.cli seed
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000 --no-proxy-headers
```

`create_db.py` asks for the superuser password once, then creates a non-superuser role and two
databases, `securefdr` and `securefdr_test`. Open http://localhost:8000/docs for the API.

Demo accounts start with the password `SEED_PASSWORD` in `.env`. Run `.\set-demo-password.cmd` to choose
your own and unlock them all. The accounts are: `superadmin@example.com`,
`officer@example.com`, `bank@example.com`, `pune.admin@example.com`, `chennai.admin@example.com`.

For the website, run this in a second terminal from `frontend`, then open http://localhost:5173:

```powershell
npm ci
npm run dev
```

Keep `--no-proxy-headers`. Without it Uvicorn trusts `X-Forwarded-For` from localhost, and anyone
testing locally could dodge the rate limits with a forged header.

## Run it with Docker

```powershell
python backend\scripts\generate_env.py
docker compose up --build
docker compose exec api python -m app.cli seed
```

Docker runs only the API and database so far, and has not been tested yet. If port 5432 is taken, change `DB_PORT` in `.env`.

## Test

```powershell
.\.venv\Scripts\python -m pytest tests\unit
.\.venv\Scripts\python -m pytest tests\integration
```

The integration suite erases and rebuilds `securefdr_test`, and refuses a database whose name does
not end in `_test`.

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Security](docs/SECURITY.md) ·
[Security testing](docs/SECURITY_TESTING.md) · [Test results](docs/TEST_RESULTS.md)
