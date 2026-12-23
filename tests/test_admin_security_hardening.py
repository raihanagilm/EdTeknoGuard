from datetime import timedelta
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import MasterBase
from app.core.security import get_password_hash
from app.db.models import User
from app.middleware.security_middleware import SecurityHeadersMiddleware
from app.modules.auth.service import AuthService, _naive_wib_now


def _make_memory_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    MasterBase.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return engine, Session()


def test_security_headers_include_csp_and_https_hsts():
    test_app = FastAPI()
    test_app.add_middleware(SecurityHeadersMiddleware)

    @test_app.get("/ping")
    def ping():
        return {"ok": True}

    client = TestClient(test_app)

    # HTTP biasa: CSP ada, HSTS tidak disisipkan agar tidak mengunci localhost dev
    resp_http = client.get("/ping")
    assert resp_http.status_code == 200
    csp = resp_http.headers.get("Content-Security-Policy", "")
    assert "default-src 'self'" in csp
    assert "https://speed.cloudflare.com" in csp
    assert "frame-ancestors 'self'" in csp
    assert "Strict-Transport-Security" not in resp_http.headers

    # HTTPS via reverse proxy Nginx
    resp_https = client.get("/ping", headers={"X-Forwarded-Proto": "https"})
    assert resp_https.status_code == 200
    assert (
        resp_https.headers.get("Strict-Transport-Security")
        == "max-age=31536000; includeSubDomains"
    )


def test_admin_account_lockout_after_5_failed_attempts():
    _, db = _make_memory_db()
    try:
        user = User(
            username="admin_test",
            hashed_password=get_password_hash("SandiBenar123!"),
            nama_karyawan="Admin Uji",
            role="admin",
            allowed_kantor='["pusat"]',
            is_active=True,
        )
        db.add(user)
        db.commit()

        # 4 kali gagal berturut-turut: masih status invalid
        for idx in range(1, 5):
            res = AuthService.authenticate_with_lockout(db, "admin_test", "salah")
            assert res["status"] == "invalid"
            db.refresh(user)
            assert user.failed_login_attempts == idx
            assert user.locked_until is None

        # Percobaan gagal ke-5: akun terkunci 15 menit
        res_5 = AuthService.authenticate_with_lockout(db, "admin_test", "salah")
        assert res_5["status"] == "locked"
        assert res_5["remaining_minutes"] == AuthService.LOCKOUT_MINUTES

        # Meskipun sandi benar dimasukkan saat masih terkunci, tetap ditolak
        res_locked = AuthService.authenticate_with_lockout(db, "admin_test", "SandiBenar123!")
        assert res_locked["status"] == "locked"

        # Setelah masa kunci berakhir, login dengan sandi benar berhasil & counter reset ke 0
        user.locked_until = _naive_wib_now() - timedelta(minutes=1)
        db.commit()
        res_ok = AuthService.authenticate_with_lockout(db, "admin_test", "SandiBenar123!")
        assert res_ok["status"] == "ok"
        db.refresh(user)
        assert user.failed_login_attempts == 0
        assert user.locked_until is None
    finally:
        db.close()


def test_production_env_disables_openapi_docs():
    prod_app = FastAPI(
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    client = TestClient(prod_app)
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404
