import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Pelanggan, PerangkatONT
from app.portal.services.customer_service import PortalCustomerService, _hash_fcm_token


class TestPortalFcmTokenBinding(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Pelanggan.__table__.create(self.engine)
        PerangkatONT.__table__.create(self.engine)
        SessionLocal = sessionmaker(bind=self.engine)
        self.db = SessionLocal()

        self.kantoran = Pelanggan(
            id_pelanggan="cust202601010001",
            nama="Kantoran",
            no_hp="081111111111",
            fcm_token="device_fcm_token_123456789012345",
            fcm_token_hash=_hash_fcm_token("device_fcm_token_123456789012345"),
            kantor="pusat",
        )
        self.meity = Pelanggan(
            id_pelanggan="cust202601010002",
            nama="Meity Rahayu",
            no_hp="082222222222",
            fcm_token=None,
            kantor="pusat",
        )
        self.db.add_all([self.kantoran, self.meity])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_reassign_fcm_token_clears_previous_owner(self):
        with patch("app.portal.services.customer_service.get_all_kantor_codes", return_value=[]):
            saved, nama, _ = PortalCustomerService.reassign_fcm_token(
                cust_id="cust202601010002",
                token="device_fcm_token_123456789012345",
                db=self.db,
                hint_kantor="pusat",
            )

        self.db.expire_all()
        kantoran = self.db.query(Pelanggan).filter_by(id_pelanggan="cust202601010001").first()
        meity = self.db.query(Pelanggan).filter_by(id_pelanggan="cust202601010002").first()

        self.assertTrue(saved)
        self.assertEqual(nama, "Meity Rahayu")
        self.assertIsNone(kantoran.fcm_token)
        self.assertIsNone(kantoran.fcm_token_hash)
        self.assertEqual(meity.fcm_token, "device_fcm_token_123456789012345")
        self.assertEqual(meity.fcm_token_hash, _hash_fcm_token("device_fcm_token_123456789012345"))

    def test_logout_app_clears_fcm_token_but_web_preserves_it(self):
        with patch("app.portal.services.customer_service.get_all_kantor_codes", return_value=[]):
            # Logout dari WEB tidak boleh menghapus token FCM HP Android
            PortalCustomerService.clear_fcm_token_on_logout(
                cust_id="cust202601010001",
                platform="WEB",
                fcm_token=None,
                db=self.db,
                hint_kantor="pusat",
            )
            self.db.expire_all()
            kantoran = self.db.query(Pelanggan).filter_by(id_pelanggan="cust202601010001").first()
            self.assertEqual(kantoran.fcm_token, "device_fcm_token_123456789012345")
            self.assertEqual(kantoran.fcm_token_hash, _hash_fcm_token("device_fcm_token_123456789012345"))

            # Logout dari APP harus mencabut token FCM dari akun
            PortalCustomerService.clear_fcm_token_on_logout(
                cust_id="cust202601010001",
                platform="APP",
                fcm_token="device_fcm_token_123456789012345",
                db=self.db,
                hint_kantor="pusat",
            )
            self.db.expire_all()
            kantoran = self.db.query(Pelanggan).filter_by(id_pelanggan="cust202601010001").first()
            self.assertIsNone(kantoran.fcm_token)
            self.assertIsNone(kantoran.fcm_token_hash)

    def test_clear_fcm_token_skips_update_when_no_match(self):
        with patch("app.portal.services.customer_service.get_all_kantor_codes", return_value=[]):
            with patch.object(self.db, "commit", wraps=self.db.commit) as spy_commit:
                PortalCustomerService._clear_fcm_token_from_other_customers(
                    token="nonexistent_fcm_token_999",
                    exclude_cust_id="cust202601010002",
                    db=self.db,
                )
                self.assertEqual(spy_commit.call_count, 0)

        self.db.expire_all()
        kantoran = self.db.query(Pelanggan).filter_by(id_pelanggan="cust202601010001").first()
        self.assertEqual(kantoran.fcm_token, "device_fcm_token_123456789012345")

    def test_clear_fcm_token_clears_only_other_customer_and_commits(self):
        self.meity.fcm_token = "device_fcm_token_123456789012345"
        self.meity.fcm_token_hash = _hash_fcm_token("device_fcm_token_123456789012345")
        self.db.commit()

        with patch("app.portal.services.customer_service.get_all_kantor_codes", return_value=[]):
            with patch.object(self.db, "commit", wraps=self.db.commit) as spy_commit:
                PortalCustomerService._clear_fcm_token_from_other_customers(
                    token="device_fcm_token_123456789012345",
                    exclude_cust_id="cust202601010002",
                    db=self.db,
                )
                self.assertEqual(spy_commit.call_count, 1)

        self.db.expire_all()
        kantoran = self.db.query(Pelanggan).filter_by(id_pelanggan="cust202601010001").first()
        meity = self.db.query(Pelanggan).filter_by(id_pelanggan="cust202601010002").first()
        self.assertIsNone(kantoran.fcm_token)
        self.assertIsNone(kantoran.fcm_token_hash)
        self.assertEqual(meity.fcm_token, "device_fcm_token_123456789012345")
        self.assertEqual(meity.fcm_token_hash, _hash_fcm_token("device_fcm_token_123456789012345"))

    def test_clear_fcm_token_uses_sha256_hash_for_long_tokens(self):
        long_token = "fcm_long_" + ("x" * 300)
        self.kantoran.fcm_token = "legacy_text_value"
        self.kantoran.fcm_token_hash = _hash_fcm_token(long_token)
        self.db.commit()

        with patch("app.portal.services.customer_service.get_all_kantor_codes", return_value=[]):
            PortalCustomerService._clear_fcm_token_from_other_customers(
                token=long_token,
                exclude_cust_id="cust202601010002",
                db=self.db,
            )

        self.db.expire_all()
        kantoran = self.db.query(Pelanggan).filter_by(id_pelanggan="cust202601010001").first()
        self.assertIsNone(kantoran.fcm_token)
        self.assertIsNone(kantoran.fcm_token_hash)

    def test_clear_fcm_token_skips_same_tenant_session(self):
        primary_session = MagicMock()
        primary_session.query.return_value.filter.return_value.limit.return_value.scalar.return_value = None
        primary_session.get_bind.return_value = SimpleNamespace(
            url=SimpleNamespace(database="edtekno_tengaran")
        )

        other_tenant_session = MagicMock()
        other_tenant_session.query.return_value.filter.return_value.limit.return_value.scalar.return_value = None

        with patch("app.portal.services.customer_service.get_all_kantor_codes", return_value=["tengaran", "slawi"]), \
             patch("app.portal.services.customer_service.TenantDatabaseManager.get_tenant_session", return_value=other_tenant_session) as mock_get_sess:
            PortalCustomerService._clear_fcm_token_from_other_customers(
                token="nonexistent_token",
                exclude_cust_id="cust202601010002",
                db=primary_session,
            )

        mock_get_sess.assert_called_once_with("slawi")
        other_tenant_session.close.assert_called_once()
