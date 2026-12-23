from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.middleware.security_middleware import SecurityHeadersMiddleware


def test_security_headers_include_x_robots_tag_noindex():
    test_app = FastAPI()
    test_app.add_middleware(SecurityHeadersMiddleware)

    @test_app.get("/health")
    def health():
        return {"ok": True}

    client = TestClient(test_app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Robots-Tag") == "noindex, nofollow, noarchive"


def test_main_robots_txt_allows_crawl_with_noindex_header():
    from app.main import app

    client = TestClient(app)
    resp = client.get("/robots.txt")
    assert resp.status_code == 200
    assert "text/plain" in resp.headers.get("content-type", "")
    assert "User-agent: *" in resp.text
    assert "Allow: /" in resp.text
    assert resp.headers.get("X-Robots-Tag") == "noindex, nofollow, noarchive"


def test_frontend_index_html_has_noindex_meta():
    index_html = Path("frontend/index.html").read_text(encoding="utf-8")
    assert 'name="robots" content="noindex, nofollow, noarchive"' in index_html
    assert 'name="googlebot" content="noindex, nofollow"' in index_html
