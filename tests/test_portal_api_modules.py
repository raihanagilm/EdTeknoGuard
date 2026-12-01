import unittest
from unittest.mock import MagicMock, patch
from starlette.testclient import TestClient
from app.main import app
from app.portal.core.security import (
    create_customer_session_token,
    verify_customer_session_token,
    create_password_reset_token,
    verify_password_reset_token,
    check_is_home_wifi,
)

class TestPortalApiModules(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_portal_speedtest_ping_endpoint(self):
        """Memastikan endpoint /portal/api/speedtest/ping merespons teks polos 'pong' berlatensi ultra rendah"""
        r = self.client.get("/portal/api/speedtest/ping")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.text, "pong")
        self.assertEqual(r.headers.get("content-type"), "text/plain; charset=utf-8")

    def test_portal_auth_me_unauthenticated(self):
        """Memastikan /portal/api/auth/me memberikan status unauthenticated saat diakses tanpa sesi"""
        r = self.client.get("/portal/api/auth/me")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertFalse(data.get("authenticated", True))
        self.assertIn("message", data)

    def test_portal_protected_endpoints_require_session(self):
        """Memastikan seluruh endpoint domain portal memblokir akses tanpa autentikasi cookie yang valid"""
        protected_endpoints = [
            "/portal/api/dashboard",
            "/portal/api/kuota",
            "/portal/api/kendala",
            "/portal/api/wifi",
        ]
        for ep in protected_endpoints:
            r = self.client.get(ep)
            self.assertEqual(
                r.status_code,
                401,
                f"Endpoint {ep} seharusnya mengembalikan HTTP 401 saat belum terautentikasi"
            )
            data = r.json()
            self.assertFalse(data.get("authenticated", True))

    def test_portal_customer_session_token_cryptography(self):
        """Memvalidasi pembuatan dan verifikasi token sesi pelanggan berbasis itsdangerous"""
        token = create_customer_session_token(
            id_pelanggan="cust202611030001",
            nama="Budi Santoso",
            status_verifikasi="TERVERIFIKASI",
            kantor="cabang",
            account_id=10
        )
        self.assertIsInstance(token, str)
        self.assertTrue(len(token) > 20)

        # Verifikasi token valid
        decoded = verify_customer_session_token(token)
        self.assertIsNotNone(decoded)
        self.assertEqual(decoded["id_pelanggan"], "cust202611030001")
        self.assertEqual(decoded["nama"], "Budi Santoso")
        self.assertEqual(decoded["kantor"], "cabang")

        # Verifikasi token yang dimanipulasi/rusak harus gagal (returns None)
        tampered_token = token[:-5] + "XXXXX"
        self.assertIsNone(verify_customer_session_token(tampered_token))
        self.assertIsNone(verify_customer_session_token(""))

    def test_password_reset_token_validation(self):
        """Memvalidasi token reset kata sandi mandiri berbatas waktu"""
        reset_token = create_password_reset_token(
            id_pelanggan="cust202611030002",
            no_hp="081234567890",
            kantor="pusat"
        )
        self.assertIsInstance(reset_token, str)

        decoded = verify_password_reset_token(reset_token)
        self.assertIsNotNone(decoded)
        self.assertEqual(decoded["id_pelanggan"], "cust202611030002")
        self.assertEqual(decoded["no_hp"], "081234567890")
        self.assertEqual(decoded["kantor"], "pusat")

        # Token palsu
        self.assertIsNone(verify_password_reset_token("invalid_token_12345"))

    def test_check_is_home_wifi_security_logic(self):
        """
        Memvalidasi logika keamanan akses WiFi rumah:
        - Jika client IP persis sama dengan IP target router -> True
        - Jika client IP berbeda (dari luar jaringan/internet) -> False
        - Jika pelanggan None -> False
        """
        mock_pelanggan = MagicMock()
        mock_pelanggan.ip_router = "192.168.1.1"
        mock_pelanggan.ip_ont = "192.168.1.1"
        mock_pelanggan.mac_address = "AA:BB:CC:DD:EE:FF"
        mock_pelanggan.nama_wifi = "MyHomeWiFi"
        mock_pelanggan.perangkat = None

        # 1. Matching IP persis
        mock_req_match = MagicMock()
        mock_req_match.headers = {"x-forwarded-for": "192.168.1.1"}
        mock_req_match.client = MagicMock(host="192.168.1.1")
        self.assertTrue(check_is_home_wifi(mock_req_match, mock_pelanggan))

        # 2. Mismatched IP (akses dari luar jaringan / seluler 4G / tetangga di 10.10.7.8 saat modem 10.10.7.3)
        mock_req_outside = MagicMock()
        mock_req_outside.headers = {"x-forwarded-for": "103.150.20.55"}
        mock_req_outside.client = MagicMock(host="103.150.20.55")
        self.assertFalse(check_is_home_wifi(mock_req_outside, mock_pelanggan))

        mock_req_neighbor = MagicMock()
        mock_req_neighbor.headers = {"x-forwarded-for": "10.10.7.8"}
        mock_req_neighbor.client = MagicMock(host="10.10.7.8")
        self.assertFalse(check_is_home_wifi(mock_req_neighbor, mock_pelanggan))

        # 3. Header X-Client-SSID tidak terverifikasi dari IP luar harus ditolak (anti-spoofing)
        mock_req_apk_spoof = MagicMock()
        mock_req_apk_spoof.headers = {"x-client-ssid": "myhomewifi", "x-client-gateway-mac": "AA:BB:CC:DD:EE:FF"}
        mock_req_apk_spoof.client = MagicMock(host="103.150.20.55")
        self.assertFalse(check_is_home_wifi(mock_req_apk_spoof, mock_pelanggan))

        mock_req_apk_diff = MagicMock()
        mock_req_apk_diff.headers = {"x-client-ssid": "tetanggawifi"}
        mock_req_apk_diff.client = MagicMock(host="10.10.7.8")
        self.assertFalse(check_is_home_wifi(mock_req_apk_diff, mock_pelanggan))

        # 4. Klien Web Browser melalui IP Publik ISP Tekno Indo Jaya (CGNAT bersama) -> ditolak (False)
        mock_pelanggan.status_lease = "bound"
        mock_req_tekno_public = MagicMock()
        mock_req_tekno_public.headers = {"x-forwarded-for": "38.253.121.5"}
        mock_req_tekno_public.client = MagicMock(host="38.253.121.5")
        self.assertFalse(check_is_home_wifi(mock_req_tekno_public, mock_pelanggan))

        # Klien dari IP Tekno tapi modem sedang offline/waiting
        mock_pelanggan.status_lease = "waiting"
        self.assertFalse(check_is_home_wifi(mock_req_tekno_public, mock_pelanggan))

        # 5. Pelanggan None
        self.assertFalse(check_is_home_wifi(mock_req_match, None))

    def test_portal_live_probe_two_path_fallback_to_local_gateway(self):
        """
        Memastikan /portal/api/dashboard/live-probe mencoba IP WAN router terlebih dahulu,
        lalu otomatis fallback ke gateway LAN 192.168.1.1 ketika klien berada di WiFi rumah,
        serta menyimpan LogPerformaONT dengan kolom model yang valid (tanpa TypeError).
        """
        from unittest.mock import patch
        from sqlalchemy import create_engine, event
        from sqlalchemy.orm import sessionmaker
        from app.db.models import TenantBase, Pelanggan, PerangkatONT, LogPerformaONT
        from app.portal.modules.dashboard.routes import portal_live_probe_signal

        engine = create_engine("sqlite:///:memory:")
        TenantBase.metadata.create_all(bind=engine)
        Session = sessionmaker(bind=engine)
        db = Session()

        @event.listens_for(LogPerformaONT, "before_insert", once=True)
        def _assign_sqlite_log_id(_mapper, _conn, target):
            if target.id_log is None:
                target.id_log = 1

        try:
            pel = Pelanggan(id_pelanggan="CUST-TEN-TEST-51", nama="Budi Test", kantor="tengaran", is_active=True)
            ont = PerangkatONT(
                id_perangkat=1,
                id_pelanggan="CUST-TEN-TEST-51",
                ip_ont="10.10.2.51",
                ip_router="10.10.2.51",
                nama_wifi="NOC ROOM",
                user_admin="superadmin",
                pass_admin="suportadmin",
                status_kredensial="VALID",
            )
            db.add_all([pel, ont])
            db.commit()

            mock_req = MagicMock()
            mock_req.headers = {}
            mock_req.cookies = {
                "edtekno_pelanggan_session": create_customer_session_token(
                    id_pelanggan="CUST-TEN-TEST-51",
                    nama="Budi Test",
                    status_verifikasi="TERVERIFIKASI",
                    kantor="tengaran",
                )
            }
            mock_req.client = MagicMock(host="10.10.2.51")

            called_ips = []

            def fake_scrape_ont(ip, **_kwargs):
                called_ips.append(ip)
                if ip == "10.10.2.51":
                    return {"success": False, "error_type": "UNREACHABLE"}
                return {
                    "success": True,
                    "rx_power": -14.13,
                    "suhu_ont": 55.0,
                    "uptime": 86400,
                    "latency_ms": 64,
                    "status_koneksi": "NORMAL",
                }

            with patch("app.services.ont_scraper_service.ONTScraperService.scrape_ont", side_effect=fake_scrape_ont):
                res = portal_live_probe_signal(mock_req, db=db)

            self.assertTrue(res["ok"])
            self.assertEqual(called_ips, ["10.10.2.51", "192.168.1.1"])
            self.assertAlmostEqual(res["signal"]["rx_power"], -14.13, places=2)
            saved_log = db.query(LogPerformaONT).filter(LogPerformaONT.id_pelanggan == "CUST-TEN-TEST-51").first()
            self.assertIsNotNone(saved_log)
            self.assertEqual(saved_log.keterangan, "Portal Live Probe (192.168.1.1)")
        finally:
            db.close()

    def test_portal_wifi_get_syncs_password_via_logged_in_scraper(self):
        """Memastikan GET /portal/api/wifi menyinkronkan password_wifi dari ONT saat DB masih kosong."""
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from app.core.database import TenantBase
        from app.db.models import Pelanggan, PerangkatONT
        from app.portal.core.security import create_customer_session_token
        from app.portal.modules.wifi.routes import portal_wifi_get

        engine = create_engine("sqlite:///:memory:")
        TenantBase.metadata.create_all(bind=engine)
        Session = sessionmaker(bind=engine)
        db = Session()

        try:
            pel = Pelanggan(id_pelanggan="CUST-TEN-WIFI-51", nama="Budi Test", kantor="tengaran", is_active=True)
            ont = PerangkatONT(
                id_perangkat=1,
                id_pelanggan="CUST-TEN-WIFI-51",
                ip_ont="10.10.2.51",
                ip_router="10.10.2.51",
                nama_wifi="NOC ROOM",
                password_wifi="",
                user_admin="superadmin",
                pass_admin="suportadmin",
                status_kredensial="VALID",
            )
            db.add_all([pel, ont])
            db.commit()

            mock_req = MagicMock()
            mock_req.headers = {}
            mock_req.cookies = {
                "edtekno_pelanggan_session": create_customer_session_token(
                    id_pelanggan="CUST-TEN-WIFI-51",
                    nama="Budi Test",
                    status_verifikasi="TERVERIFIKASI",
                    kantor="tengaran",
                )
            }
            mock_req.client = MagicMock(host="10.10.2.51")

            with patch("app.services.scraper.zte_scraper.ZTEScraper.attempt_login", return_value=(True, MagicMock())), \
                 patch(
                     "app.services.scraper.zte_scraper.ZTEScraper.extract_device_and_wifi_data",
                     return_value={"nama_wifi": "NOC ROOM", "password_wifi": "12345679", "mac_address": "94:BF:80:34:59:4C", "jenis_modem": "F663NV3A"},
                 ), \
                 patch("app.services.scraper.zte_scraper.ZTEScraper.logout", return_value=True) as mock_logout:
                res = portal_wifi_get(mock_req, db=db)

            self.assertTrue(res["ok"])
            self.assertEqual(res["nama_wifi"], "NOC ROOM")
            self.assertEqual(res["password_wifi"], "12345679")
            self.assertEqual(ont.password_wifi, "12345679")
            self.assertTrue(mock_logout.called)
        finally:
            db.close()

if __name__ == "__main__":
    unittest.main()

