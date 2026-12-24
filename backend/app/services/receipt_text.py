"""Find receipt fields in text and compare them with what the institution typed.

The text comes from a file somebody uploaded, so it is untrusted: it is matched against fixed
patterns only, and the result is a hint for people. Nothing here changes a status.
"""
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

_NO = r"(?:no\.?|number|#)"
# The label must start the line, so "Maturity amount" is never taken for "Amount".
LABELS = {
    "bank_name": r"(?:bank\s+name|name\s+of\s+(?:the\s+)?bank|bank(?=\s*:))",
    "branch": r"(?:branch(?:\s+name)?(?!\s+(?:manager|code|head)))",
    "reference_number": rf"(?:(?:fdr?|td|fixed\s+deposit|deposit|receipt|certificate|reference|fdr?\s+receipt)\s*{_NO})",
    "amount": r"(?:deposit\s+amount|principal(?:\s+amount)?|amount(?:\s+(?:deposited|of\s+deposit))?)",
    "issue_date": r"(?:(?:issue|deposit|value|opening)\s+date|date\s+of\s+(?:issue|deposit|opening))",
    "maturity_date": r"(?:maturity\s+date|date\s+of\s+maturity|due\s+date)",
    "interest_rate": r"(?:(?:interest\s+rate|rate\s+of\s+interest|roi)(?:\s*\([^)]{0,20}\))?)",
    "institution": r"(?:deposited\s+by|depositor(?:'s)?(?:\s+name)?|name\s+of\s+(?:the\s+)?depositor|in\s+favou?r\s+of)",
}
_START = {field: re.compile(rf"\s*{label}\s*[:\-]?\s*(?P<value>.*)$", re.I) for field, label in LABELS.items()}
_DATES = ("%d-%m-%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%B-%Y")
MAX_VALUE = 160


def _date(text: str) -> str | None:
    m = re.search(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[-/. ](?:\d{1,2}|[A-Za-z]{3,9})[-/., ]\s?\d{4}", text)
    if not m:
        return None
    plain = re.sub(r"[-/., ]+", "-", m[0])
    for form in _DATES:
        try:
            return datetime.strptime(plain, form).date().isoformat()
        except ValueError:
            continue
    return None


def _number(text: str) -> str | None:
    m = re.search(r"\d[\d,]{0,20}(?:\.\d{1,2})?", text)
    try:
        return str(Decimal(m[0].replace(",", ""))) if m else None
    except InvalidOperation:
        return None


def _reference(text: str) -> str | None:
    m = re.match(r"[A-Za-z0-9][A-Za-z0-9/\-]{2,63}", text)
    return m[0].upper() if m and re.search(r"\d", m[0]) else None


def _words(text: str) -> str | None:
    text = "".join(c for c in text if c.isprintable()).strip(" .:-")
    return text[:MAX_VALUE] if re.search(r"[^\W\d_]", text) else None


_READ = {"amount": _number, "interest_rate": _number, "issue_date": _date, "maturity_date": _date,
         "reference_number": _reference}


def find_fields(rows: list[tuple[str, float]]) -> dict[str, dict]:
    """rows: (line of text, confidence from 0 to 1). The first usable value for each field wins."""
    found: dict[str, dict] = {}
    for i, (line, confidence) in enumerate(rows):
        for field, pattern in _START.items():
            if field in found or not (m := pattern.match(line)):
                continue
            text = m["value"].strip()
            if not text and i + 1 < len(rows):  # label on one line, value on the next
                text, below = rows[i + 1]
                confidence = min(confidence, below)
                if any(p.match(text) for p in _START.values()):
                    continue
            if value := _READ.get(field, _words)(text):
                found[field] = {"value": value, "confidence": round(confidence, 2)}
    return found


def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def _same(entered, found: str) -> bool:
    if isinstance(entered, date):
        return entered.isoformat() == found
    if isinstance(entered, Decimal):
        return entered == Decimal(found)
    return _plain(entered) == _plain(found)


def compare(entered: dict, fields: dict[str, dict]) -> list[dict]:
    rows = []
    for field in LABELS:
        value, hit = entered.get(field), fields.get(field)
        if value is None:
            result = "not_entered" if hit else None
        else:
            result = "not_found" if not hit else "match" if _same(value, hit["value"]) else "differs"
        if result:
            rows.append({"field": field, "entered": None if value is None else str(value),
                         "found": hit and hit["value"], "confidence": hit and hit["confidence"], "result": result})
    return rows
