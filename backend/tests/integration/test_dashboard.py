from datetime import date, timedelta

from .conftest import sign_in
from .test_fdr import new


def get(client, h, part="summary"):
    r = client.get(f"/api/dashboard/{part}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_figures_match_records_and_stay_within_the_institution(client, world):
    a, b = sign_in(client, world.a_admin), sign_in(client, world.b_admin)
    soon = date.today() + timedelta(20)
    new(client, a, reference_number="D-1", amount="100.50", maturity_date=str(soon))
    new(client, a, reference_number="D-2", amount="200", maturity_date="2025-06-01")
    s = get(client, a)
    assert (s["total_fdrs"], s["total_amount"], s["by_status"]["draft"]) == (2, "300.50", 2)
    assert s["maturity"]["matured"] == 1 and s["maturity"]["within_30_days"] == 1
    assert s["users"] is None and s["institutions"] is None and s["security_alerts_24h"] is None
    points = get(client, a, "analytics")["maturing_by_month"]
    assert len(points) == 12
    assert [p["amount"] for p in points if p["count"]] == ["100.50"]
    empty = get(client, b)
    assert empty["total_fdrs"] == 0 and float(empty["total_amount"]) == 0
    assert not any(p["count"] for p in get(client, b, "analytics")["maturing_by_month"])


def test_roles(client, world):
    new(client, sign_in(client, world.a_admin))
    officer = get(client, sign_in(client, world.officer))
    assert officer["by_status"]["draft"] == 0 and officer["institutions"] and officer["users"] is None
    root = get(client, sign_in(client, world.root))
    assert root["by_status"]["draft"] >= 1 and root["users"] and root["security_alerts_24h"] is not None
    assert client.get("/api/dashboard/summary", headers=sign_in(client, world.bank)).status_code == 403
