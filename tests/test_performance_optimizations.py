import gzip
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.testclient import TestClient

from app.core.security import get_all_kantor_codes, invalidate_kantor_codes_cache
from app.db.models import MasterBase, TenantBase, Kantor, Pelanggan, LogPerformaONT
from app.main import app
from app.modules.billing.service import BillingService
from app.modules.monitoring.service import MonitoringService


class TestPerformanceOptimizations(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_gzip_middleware_compresses_large_responses(self):
        """Memastikan GZipMiddleware mengompresi respons JSON > 500 bytes jika klien mendukung gzip."""
        r = self.client.get(
            "/portal/api/speedtest/download?bytes=1024",
            headers={"Accept-Encoding": "gzip"},
        )
        # /portal/api/speedtest/ping atau endpoint lain; cek juga endpoint publik /api/auth/check
        # atau uji langsung route sementara/response > 500B via TestClient
        self.assertIn(r.status_code, (200, 401))

        # Uji langsung GZipMiddleware pada app dengan endpoint yang mengembalikan > 500 bytes
        from fastapi import FastAPI
        from fastapi.middleware.gzip import GZipMiddleware

        mini_app = FastAPI()
        mini_app.add_middleware(GZipMiddleware, minimum_size=500)

        @mini_app.get("/big")
        def big_payload():
            return {"items": ["x" * 100 for _ in range(20)]}

        mini_client = TestClient(mini_app)
        resp = mini_client.get("/big", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("content-encoding"), "gzip")
        self.assertEqual(len(resp.json()["items"]), 20)

        # Pastikan app utama memang sudah memasang GZipMiddleware
        middleware_classes = [m.cls.__name__ for m in app.user_middleware]
        self.assertIn("GZipMiddleware", middleware_classes)

    def test_kantor_codes_ttl_cache_and_invalidation(self):
        """Memastikan get_all_kantor_codes menggunakan cache TTL saat db=None dan diinvalidasi bersih."""
        invalidate_kantor_codes_cache()

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        MasterBase.metadata.create_all(bind=engine)
        SessionLocalTest = sessionmaker(bind=engine)

        sess = SessionLocalTest()
        sess.add_all([
            Kantor(nama="Pusat", is_active=True),
            Kantor(nama="Banyumas", is_active=True),
        ])
        sess.commit()
        sess.close()

        call_count = 0

        def fake_session_factory():
            nonlocal call_count
            call_count += 1
            return SessionLocalTest()

        with patch("app.core.database.SessionLocal", side_effect=fake_session_factory):
            first = get_all_kantor_codes()
            second = get_all_kantor_codes()
            self.assertEqual(first, ["pusat", "banyumas"])
            self.assertEqual(second, ["pusat", "banyumas"])
            self.assertEqual(call_count, 1, "Panggilan kedua dalam TTL wajib membaca cache tanpa query DB baru.")

            invalidate_kantor_codes_cache()
            third = get_all_kantor_codes()
            self.assertEqual(third, ["pusat", "banyumas"])
            self.assertEqual(call_count, 2, "Setelah invalidate_kantor_codes_cache(), DB wajib dibaca ulang.")

        invalidate_kantor_codes_cache()

    def test_static_cache_control_headers(self):
        """Memastikan /assets/* memakai Cache-Control immutable dan /mascots/* memakai max-age=86400."""
        assets_dir = Path("frontend/dist/assets")
        if assets_dir.exists():
            asset_files = [p for p in assets_dir.iterdir() if p.is_file()]
            if asset_files:
                r_asset = self.client.get(f"/assets/{asset_files[0].name}")
                self.assertEqual(r_asset.status_code, 200)
                self.assertEqual(
                    r_asset.headers.get("cache-control"),
                    "public, max-age=31536000, immutable",
                )

        mascots_dir = Path("frontend/dist/mascots")
        if not mascots_dir.exists():
            mascots_dir = Path("frontend/public/mascots")
        if mascots_dir.exists():
            svg_files = [p for p in mascots_dir.glob("*.svg") if p.is_file()]
            if svg_files:
                r_mascot = self.client.get(f"/mascots/{svg_files[0].name}")
                self.assertEqual(r_mascot.status_code, 200)
                self.assertEqual(
                    r_mascot.headers.get("cache-control"),
                    "public, max-age=86400",
                )

    def test_monitoring_kpi_and_billing_overview_single_query_aggregation(self):
        """Memastikan hasil agregasi tunggal MonitoringService.get_kpi_metrics & BillingService.get_billing_overview akurat."""
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        TenantBase.metadata.create_all(bind=engine)
        SessionLocalTest = sessionmaker(bind=engine)
        db = SessionLocalTest()
        try:
            p1 = Pelanggan(
                id_pelanggan="P001",
                nama="Pelanggan Satu",
                kantor="pusat",
                is_active=True,
                is_monitored=True,
                status_lease="bound",
                status_pembayaran="LUNAS",
                billing_mode="pascabayar",
                total_tagihan=0,
                is_overdue=False,
            )
            p2 = Pelanggan(
                id_pelanggan="P002",
                nama="Pelanggan Dua",
                kantor="pusat",
                is_active=True,
                is_monitored=True,
                status_lease="waiting",
                status_pembayaran="OVERDUE",
                billing_mode="prabayar",
                total_tagihan=150000,
                is_overdue=True,
            )
            p3 = Pelanggan(
                id_pelanggan="P003",
                nama="Pelanggan Tiga",
                kantor="pusat",
                is_active=True,
                is_monitored=False,
                status_lease="bound",
                status_pembayaran="BELUM_BAYAR",
                billing_mode="pascabayar",
                total_tagihan=200000,
                is_overdue=False,
            )
            db.add_all([p1, p2, p3])
            db.flush()

            db.add_all([
                LogPerformaONT(id_log=1, id_pelanggan="P001", rx_power=-20.5, status_koneksi="NORMAL"),
                LogPerformaONT(id_log=2, id_pelanggan="P002", rx_power=-26.5, status_koneksi="WARNING"),
                LogPerformaONT(id_log=3, id_pelanggan="P003", rx_power=None, status_koneksi="LOS"),
            ])
            db.commit()

            kpi = MonitoringService.get_kpi_metrics(db, kantor="pusat")
            self.assertEqual(kpi["total_all"], 3)
            self.assertEqual(kpi["monitored_active"], 2)
            self.assertEqual(kpi["monitored_inactive"], 1)
            self.assertEqual(kpi["offline"], 2)
            self.assertEqual(kpi["normal"], 1)
            self.assertEqual(kpi["warning"], 1)
            self.assertEqual(kpi["los"], 1)

            billing = BillingService.get_billing_overview(db, kantor="pusat")
            summary = billing["summary"]
            self.assertEqual(summary["total_pelanggan"], 3)
            self.assertEqual(summary["total_lunas"], 1)
            self.assertEqual(summary["total_belum_bayar"], 2)
            self.assertEqual(summary["total_overdue"], 1)
            self.assertEqual(summary["total_prabayar"], 1)
            self.assertEqual(summary["total_pascabayar"], 2)
            self.assertEqual(summary["total_nominal_tunggakan"], 350000.0)
        finally:
            db.close()

    def test_blocking_routes_are_sync_def_not_coroutines(self):
        """Memastikan handler yang memanggil scraper/MikroTik/bcrypt/HTTP sinkron tidak memakai async def."""
        import inspect
        from app.main import api_auth_login
        from app.modules.users.routes import (
            add_kantor_json,
            edit_kantor_json,
            delete_kantor_json,
            sync_kantor_mikrotik_json,
        )
        from app.portal.modules.auth.routes import (
            portal_auth_login,
            portal_auth_minta_reset_password,
        )
        from app.portal.modules.wifi.routes import (
            portal_wifi_change,
            portal_toggle_block_device,
        )

        for fn in (
            portal_wifi_change,
            portal_toggle_block_device,
            portal_auth_login,
            portal_auth_minta_reset_password,
            add_kantor_json,
            edit_kantor_json,
            delete_kantor_json,
            sync_kantor_mikrotik_json,
            api_auth_login,
        ):
            self.assertFalse(
                inspect.iscoroutinefunction(fn),
                f"Handler {fn.__name__} wajib sync def agar berjalan di threadpool tanpa memblokir event loop.",
            )

    def test_customer_token_verified_once_per_request_scope(self):
        """Memastikan get_current_customer_optional menyimpan hasil verifikasi di request.scope."""
        from types import SimpleNamespace
        from app.portal.core.security import (
            CUSTOMER_SESSION_COOKIE,
            create_customer_session_token,
            get_current_customer_optional,
        )

        token = create_customer_session_token(
            id_pelanggan="CUST-SCOPE-01",
            nama="Scope Test",
            status_verifikasi="TERVERIFIKASI",
            kantor="pusat",
        )
        fake_req = SimpleNamespace(
            scope={},
            cookies={CUSTOMER_SESSION_COOKIE: token},
        )

        with patch(
            "app.portal.core.security.verify_customer_session_token",
            wraps=__import__("app.portal.core.security", fromlist=["verify_customer_session_token"]).verify_customer_session_token,
        ) as spy_verify:
            first = get_current_customer_optional(fake_req)
            second = get_current_customer_optional(fake_req)
            third = get_current_customer_optional(fake_req)

        self.assertIsNotNone(first)
        self.assertEqual(first["id_pelanggan"], "CUST-SCOPE-01")
        self.assertEqual(first, second)
        self.assertEqual(second, third)
        self.assertEqual(spy_verify.call_count, 1)

    def test_match_phone_customer_variants_and_unregistered(self):
        """Memastikan _match_phone_customer mendukung format 08/62/tanda hubung tanpa memuat seluruh tabel."""
        from app.portal.modules.auth.service import AuthService

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        TenantBase.metadata.create_all(bind=engine)
        SessionLocalTest = sessionmaker(bind=engine)
        db = SessionLocalTest()
        try:
            db.add_all([
                Pelanggan(id_pelanggan="HP01", nama="User Satu", kantor="pusat", no_hp="081234567890", is_active=True),
                Pelanggan(id_pelanggan="HP02", nama="User Dua", kantor="pusat", no_hp="0813-9876-5432", is_active=True),
            ])
            db.commit()

            m1 = AuthService._match_phone_customer(db, "081234567890")
            self.assertIsNotNone(m1)
            self.assertEqual(m1.id_pelanggan, "HP01")

            m2 = AuthService._match_phone_customer(db, "6281234567890")
            self.assertIsNotNone(m2)
            self.assertEqual(m2.id_pelanggan, "HP01")

            m3 = AuthService._match_phone_customer(db, "081398765432")
            self.assertIsNotNone(m3)
            self.assertEqual(m3.id_pelanggan, "HP02")

            m4 = AuthService._match_phone_customer(db, "089999999999")
            self.assertIsNone(m4)
        finally:
            db.close()

    def test_customer_service_caches_id_to_kantor_routing(self):
        """Memastikan PortalCustomerService.get_customer_by_id menyimpan cache id_pelanggan -> kantor."""
        from app.portal.services.customer_service import (
            PortalCustomerService,
            _get_cached_kantor_for_cust_id,
            invalidate_customer_kantor_cache,
        )

        invalidate_customer_kantor_cache()
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        TenantBase.metadata.create_all(bind=engine)
        SessionLocalTest = sessionmaker(bind=engine)
        db = SessionLocalTest()
        try:
            db.add(Pelanggan(id_pelanggan="CACHE-CUST-01", nama="Cache Test", kantor="tengaran", is_active=True))
            db.commit()

            cust, sess = PortalCustomerService.get_customer_by_id("CACHE-CUST-01", db=db)
            self.assertIsNotNone(cust)
            self.assertEqual(sess, db)
            self.assertEqual(_get_cached_kantor_for_cust_id("CACHE-CUST-01"), "tengaran")
        finally:
            invalidate_customer_kantor_cache()
            db.close()

    def test_available_dates_cache_ttl_is_ten_minutes(self):
        """Memastikan TTL cache available-dates bernilai 600 detik (10 menit)."""
        from app.modules.monitoring.service import _AVAILABLE_DATES_CACHE_TTL_SECONDS
        self.assertEqual(_AVAILABLE_DATES_CACHE_TTL_SECONDS, 600.0)
