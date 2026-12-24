import json
import subprocess
import sys
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.models.enums import OcrStatus
from app.services import read_worker, reading
from app.services.receipt_text import compare, find_fields


def values(*lines):
    return {k: v["value"] for k, v in find_fields([(line, 1.0) for line in lines]).items()}


@pytest.mark.parametrize("line,field,value", [
    ("Deposit Amount: Rs. 5,00,000/-", "amount", "500000"), ("Principal ₹12,50,000.50", "amount", "1250000.50"),
    ("Date of Issue : 01/12/2026", "issue_date", "2026-12-01"), ("Maturity Date 1 Dec 2027", "maturity_date", "2027-12-01"),
    ("Due date 2027-12-01", "maturity_date", "2027-12-01"), ("Date of maturity: 03 December, 2027", "maturity_date", "2027-12-03"),
    ("FDR No. ab/12-9", "reference_number", "AB/12-9"), ("Rate of Interest (p.a.) 6.75%", "interest_rate", "6.75"),
    ("Name of the Bank: State Bank", "bank_name", "State Bank"), ("BRANCH NAME - Kothrud", "branch", "Kothrud"),
    ("Name of depositor: ABC College", "institution", "ABC College")])
def test_common_wordings(line, field, value):
    assert values(line) == {field: value}


@pytest.mark.parametrize("line", [
    "Maturity Amount Rs. 9,99,999", "Bank of India", "Branch Manager", "Issue date 32-13-2026", "Receipt number none",
    "Amount", "", "x" * 5000, "Amount " + "9" * 5000 + "x"])
def test_misleading_or_broken_lines(line):
    assert "amount" not in values(line) or line.startswith("Amount 9")
    assert not {"bank_name", "branch", "issue_date", "reference_number"} & set(values(line))


def test_value_on_the_next_line_and_first_one_wins():
    assert values("Bank name", "Example Bank", "Branch", "Maturity date", "01-12-2027", "Bank name Other") == {
        "bank_name": "Example Bank", "maturity_date": "2027-12-01"}


def test_compare():
    fields = {k: {"value": v, "confidence": 1.0} for k, v in {
        "bank_name": "EXAMPLE  BANK, of India", "amount": "500000", "maturity_date": "2027-12-01",
        "interest_rate": "6.75"}.items()}
    rows = {r["field"]: r["result"] for r in compare({
        "bank_name": "Example Bank of India", "branch": "Pune", "amount": Decimal("500000.00"),
        "maturity_date": date(2027, 11, 1), "interest_rate": None}, fields)}
    assert rows == {"bank_name": "match", "branch": "not_found", "amount": "match", "maturity_date": "differs",
                    "interest_rate": "not_entered"}


def test_image_text_keeps_the_ocr_confidence(monkeypatch):
    """Uses recorded Tesseract-style output. Tesseract itself is not needed or tested here."""
    head = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    rows = ["5\t1\t1\t1\t1\t1\t0\t0\t9\t9\t90\tBranch", "5\t1\t1\t1\t1\t2\t0\t0\t9\t9\t40\tPune",
            "4\t1\t1\t1\t2\t0\t0\t0\t9\t9\t-1\t"]
    monkeypatch.setattr(read_worker.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(stdout="\n".join([head, *rows]).encode()))
    got = read_worker.read(b"", "image/png", "tesseract")
    assert find_fields(got["rows"]) == {"branch": {"value": "Pune", "confidence": 0.65}}


def test_worker_gets_no_secrets(monkeypatch):
    seen = {}

    def fake(args, **kwargs):
        seen.update(kwargs, args=args)
        return SimpleNamespace(stdout=json.dumps({"status": "unavailable"}).encode())
    monkeypatch.setattr(reading.subprocess, "run", fake)
    monkeypatch.setenv("JWT_SECRET", "leak")
    monkeypatch.setenv("DB_PASSWORD", "leak")
    assert reading.extract(b"x", "image/png") == {"status": OcrStatus.UNAVAILABLE}
    assert set(seen["env"]) <= set(reading._KEEP) and seen["timeout"] and seen["args"][:2] == [sys.executable, "-I"]


@pytest.mark.parametrize("error,reason", [(subprocess.TimeoutExpired("x", 1), "timeout"), (OSError(), "reader_crashed")])
def test_hanging_or_crashing_reader_is_contained(monkeypatch, error, reason):
    def fail(*_, **__):
        raise error
    monkeypatch.setattr(reading.subprocess, "run", fail)
    assert reading.extract(b"x", "application/pdf") == {"status": OcrStatus.FAILED, "reason": reason}


def test_real_hang_is_killed(monkeypatch, tmp_path):
    slow = tmp_path / "slow.py"
    slow.write_text("import time; time.sleep(30)")
    monkeypatch.setattr(reading, "WORKER", slow)
    monkeypatch.setattr(reading.settings, "read_timeout_seconds", 1)
    assert reading.extract(b"x", "application/pdf")["reason"] == "timeout"
