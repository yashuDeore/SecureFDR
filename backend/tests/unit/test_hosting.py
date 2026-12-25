"""Settings that only a hosted copy uses."""
import ssl

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import errors, website
from app.core.config import Settings, settings
from app.middleware import http


def make(**over):
    keys = {"jwt_secret": "a" * 40, "audit_hmac_key": "b" * 40, "mfa_key": "c" * 40}
    return Settings(_env_file=None, **{**keys, **over})


def test_hosted_database_always_checks_the_certificate():
    s = make(DATABASE_URL=" postgresql://me:p%40ss@db.example.com/shop?sslmode=disable&channel_binding=require ")
    url = s.database_url
    assert (url.drivername, url.host, url.database, url.password) == ("postgresql+pg8000", "db.example.com", "shop", "p@ss")
    assert not url.query
    context = s.database_options["ssl_context"]
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert "p%40ss" not in repr(s) and "p@ss" not in repr(s)


def test_local_database_is_unchanged(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    s = make(db_password="x")
    assert s.database_url.host == "127.0.0.1" and "ssl_context" not in s.database_options


@pytest.mark.parametrize("header,sent,expected", [
    ("", {"cf-connecting-ip": "203.0.113.9", "x-forwarded-for": "203.0.113.9"}, "10.0.0.1"),  # off: forged, ignored
    ("CF-Connecting-IP", {"cf-connecting-ip": "203.0.113.9"}, "203.0.113.9"),
    ("CF-Connecting-IP", {"x-forwarded-for": "203.0.113.9"}, "10.0.0.1"),
    ("CF-Connecting-IP", {"cf-connecting-ip": "1.2.3.4, 5.6.7.8"}, "10.0.0.1"),
    ("CF-Connecting-IP", {"cf-connecting-ip": "2001:db8::1"}, "2001:db8::1")])
def test_visitor_address(monkeypatch, header, sent, expected):
    monkeypatch.setattr(settings, "client_ip_header", header)
    scope = {"type": "http", "client": ("10.0.0.1", 5), "headers": [(k.encode(), v.encode()) for k, v in sent.items()]}
    assert http._visitor(scope) == expected


def test_website_pages(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app-1.js").write_text("1")
    (tmp_path / "index.html").write_text("the website")
    (tmp_path / "favicon.svg").write_text("<svg/>")
    (tmp_path.parent / "secret.txt").write_text("private")
    app = FastAPI()
    errors.install(app)
    website.install(app, tmp_path)
    c = TestClient(app)
    assert c.get("/").text == c.get("/fdrs/123").text == "the website"
    assert "immutable" in c.get("/assets/app-1.js").headers["cache-control"]
    assert c.get("/assets/none.js").status_code == c.get("/api/none").status_code == c.get("/api").status_code == 404
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt"):
        assert "private" not in c.get(path).text


def test_website_rules_do_not_loosen_the_api(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "website_dir", tmp_path)
    assert http._csp("/api/fdr") == http._API_CSP and http._csp("/fdrs") == http._SITE_CSP
    assert http._csp("/docs") == http._DOCS_CSP
    monkeypatch.setattr(settings, "app_env", "production")
    assert http._csp("/docs") == http._SITE_CSP
