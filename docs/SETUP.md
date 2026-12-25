# Set up SecureFDR

## Set up step by step (Windows, PowerShell)

You need Python 3.14, PostgreSQL 16 or later and Node.js 22.12 or later. Run everything from `backend`,
except where a step says otherwise.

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

Demo accounts start with the password `SEED_PASSWORD` in `.env`. Run `.\set-demo-password.cmd` from the project folder to choose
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

**Not tested yet:** the setup is written, but has never been started with Docker.

Docker runs its own copy of the website, server and database. It does not share data with a copy started by
`start.cmd`, and both use the same addresses, so stop that one first. From the project folder:

```powershell
python backend\scripts\generate_env.py
docker compose up --build
```

`generate_env.py` keeps an existing `.env` and only adds a missing `MFA_KEY`. When everything is running, create the demo accounts from a second terminal:

```powershell
docker compose exec api python -m app.cli seed
```

Then open http://localhost:5173. Password reset messages are kept inside the container. To read them:

```powershell
docker compose exec api sh -c "cat /outbox/*"
```

## Test

From `backend`:

```powershell
.\.venv\Scripts\python -m pytest tests\unit
.\.venv\Scripts\python -m pytest tests\integration
```

The integration suite erases and rebuilds `securefdr_test`, and refuses a database whose name does
not end in `_test`.

## Lost phone

Sign in with a backup code, or ask another super administrator to turn two-step sign-in off under Users. For the demo
accounts, `set-demo-password.cmd` also turns it off.

## Forgot password without a mail server

A development copy saves the message as a text file in the `outbox`
folder. Open the newest file and copy its link into the browser. Delete old files when you are done.
