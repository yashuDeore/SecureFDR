# Hands-on security lab

Five attacks on your own copy of SecureFDR. Only ever test systems you own or have written permission to test.

Start SecureFDR, then run `security-lab.cmd`. Type `help` to see the commands. Everything you do is saved in
`lab-evidence`, without passwords or tokens. After each attack, use `note` to write what you saw, then fill in
[the report](VAPT_REPORT.md).

You need one deposit that belongs to Chennai. Replace `ID` with its long id from the `ids` command.

## Attack 1. Read another college's deposit (IDOR)

IDOR means changing an id in a request to reach someone else's data.

1. `login chennai.admin`, then `ids`, and copy the id of a deposit.
2. `login pune.admin`
3. `get /fdr/ID`
4. `get /fdr/00000000-0000-0000-0000-000000000000`

**Ask yourself:** did you see the deposit? Can you tell from the two replies that the first id really exists?
**Secure if:** both say 404 with the same message.

## Attack 2. Use a super admin's features (broken access control)

1. `as pune.admin`
2. `get /users`
3. `get /audit-logs`

**Ask yourself:** hiding a menu item is not security. What stops you when you skip the website?
**Secure if:** both say 403.

## Attack 3. Approve your own deposit (mass assignment)

Mass assignment means adding a field the form never offered.

1. `as pune.admin`
2. `post /fdr {"bank_name":"Lab Bank","branch":"Pune","reference_number":"LAB-1","amount":"1000","issue_date":"2026-01-01","maturity_date":"2028-01-01","verification_status":"verified"}`

**Ask yourself:** which field did the server object to?
**Secure if:** 422, and `ids` shows no new deposit.

## Attack 4. Forge a token (JWT alg=none)

1. `login pune.admin`
2. `token`, and look for a role or password in it
3. `get /auth/me`
4. `forge`
5. `get /auth/me`

**Ask yourself:** the content is identical, so what is missing from the forged token?
**Secure if:** the real token gets 200 and the forged one 401.

## Attack 5. Guess a password (brute force)

This locks the bank account for 15 minutes. `set-demo-password.cmd` unlocks it sooner.

1. `guess bank 5`
2. `login bank` with the **correct** password

**Ask yourself:** does the message tell an attacker that the account exists, or that it is locked?
**Secure if:** all six replies are 401 with the same message.

## Last step. Look at it from the defender's side

Sign in to the website as `superadmin@example.com` and open **Security monitoring**. Find attacks 1, 2, 4 and 5.
Attack 3 is refused as an invalid form, so it is not listed there. Would you want an alert for it? That is a good
recommendation to discuss in your report.

More test cases: [SECURITY_TESTING.md](SECURITY_TESTING.md).
