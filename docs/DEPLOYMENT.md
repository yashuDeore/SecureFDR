# Put a demo copy online

This uses two free services: **Neon** for the database and **Render** for the website and the API. Neither needs a
bank card at the time of writing (December 2026). Their free offers change, so check their pricing pages.

It is a demo, not a real service. Never enter real people, colleges or receipts.

## What to expect from the free plans

- The site sleeps after 15 minutes without visitors. The next visit takes about a minute.
- While it sleeps, reminders are not sent. They catch up when it wakes.
- Files on Render's free disk disappear, so receipts are kept in the database (`DOCUMENT_STORAGE=database`).
  Neon's free database holds 1 GB.
- No email is sent, so "Forgot password" does not work there.

## 1. Create the database

1. Sign up at https://neon.com and create a project named `securefdr` in the **Singapore** region.
2. Click **Connect**, turn **Connection pooling** off, and copy the address that starts with `postgresql://`.
   It contains a password, so never share it or put it in a file of this project.

## 2. Put the app online

1. Sign up at https://render.com with GitHub, and give it access to this repository only.
2. Choose **New**, then **Blueprint**, and pick the repository. Render reads `render.yaml`.
3. Render asks for two values:
   - `DATABASE_URL`: the address from Neon
   - `SEED_PASSWORD`: a new password for the demo accounts, at least 12 characters, used nowhere else
4. Check that the plan is **Free**, then start it. The first build takes several minutes.

The start script prepares the database, creates the demo accounts and starts the app. If a step fails, the version
does not go online, and Render's log shows why.

## 3. After it is online

- Anyone who knows the demo password can use every role, including super administrator. Share it with care.
- Turn on two-step sign-in for the super administrator if you share only the college account's password.
- Changing `SEED_PASSWORD` later does not change existing accounts. Use **Profile** in the app.
- New versions go online only when you choose **Manual Deploy** in Render.
- PyMuPDF, which reads the PDFs, has the AGPL-3.0 licence. It expects visitors of a public site to be able to get the
  source code, so make the repository public before you share the site, or replace that library.

## How it is protected

| Topic | How |
|---|---|
| Encryption | Render provides HTTPS. The database connection always checks the certificate and the server's name |
| Secrets | Render makes the keys. None are in this repository |
| Visitor addresses | `CF-Connecting-IP`, which Cloudflare sets in front of Render. Other forwarded headers are ignored |
| Host names | Only the address that Render gives the app is accepted |
| Search engines | Asked not to list the demo |
