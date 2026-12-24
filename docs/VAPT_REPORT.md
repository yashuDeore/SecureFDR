# SecureFDR security assessment

> Fill this in from your own test runs. Leave a result as "Not run" until you have evidence for it.

| | |
|---|---|
| Tester | |
| Dates | |
| Target | Local copy, `http://127.0.0.1:8000` (API) and `http://localhost:5173` (website) |
| Approach | Grey box: test accounts for every role, and access to the source code |
| Permission | The tester owns the application and the computer it runs on |
| Out of scope | Denial of service, the operating system, PostgreSQL itself |

## Summary

_Write this last: what you tested, what you found and what matters most, in five sentences or fewer._

## Results

| # | Test | OWASP category | Expected | What I saw | Result | Evidence file |
|---|---|---|---|---|---|---|
| 1 | IDOR on another college's deposit | API1 Broken object level authorization | Refused, and an alert | 24 Dec 2026, 10:09 pm: signed in as Pune, opened the address of Chennai deposit `1e7d77c5-526e-44b9-a329-c06eeddce838`. The page said "This receipt does not exist, or you do not have access to it". Four high alerts, "Tried another institution's data", were recorded | Pass | Two screenshots: the refused page and the Security events list |
| 2 | Super admin features as a college | API5 Broken function level authorization | 403 | | Not run | |
| 3 | Mass assignment of the status | API3 Broken object property level authorization | 422 | | Not run | |
| 4 | Forged token, alg=none | API2 Broken authentication | 401 | | Not run | |
| 5 | Password guessing | API2 Broken authentication | 401, then locked | | Not run | |

Result is one of: Pass, Fail, Not run.

## Findings

Copy this block for each weakness you confirm. If there are none, say so and list what you tested.

### F-1. Title

- **Severity:** Critical, High, Medium, Low or Informational, and why
- **Where:** route or page
- **Steps to reproduce:**
- **Impact:** what an attacker gains
- **Evidence:**
- **Recommendation:**
- **Retest:** date and result

## Known limits of the application

These come from the project's documentation, not from testing.

- The virus check on uploads is a prototype, not a real scanner.
- The bank check is simulated.
- It runs over HTTP on one computer. A real deployment needs HTTPS.

## What was not tested

_List it honestly. Reviewers trust a report that shows its limits._
