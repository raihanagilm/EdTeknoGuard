"""
PortalCustomerService - Layer Service Terpusat untuk Operasional Pelanggan Portal TeknoCust.
Mematuhi Protokol P2-02 (vibe-coding-guardrails):
Memisahkan kueri database (SQL/ORM) dari layer Route/Controller ke Service/Repository.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import logging
import threading
import time
from typing import Optional, List, Tuple, Dict, Any
from sqlalchemy.orm import Session
from app.db.models import Pelanggan, SystemSetting, LogPerformaONT
from app.core.tenant_database import TenantDatabaseManager, sanitize_db_name
from app.core.security import get_all_kantor_codes

logger = logging.getLogger("portal_customer_service")


def _hash_fcm_token(token: str) -> str:
    """Menghasilkan SHA-256 hex huruf kecil untuk lookup kolom fcm_token_hash yang terindeks."""
    return hashlib.sha256((token or "").strip().encode("utf-8")).hexdigest()

_CUST_ID_KANTOR_CACHE: Dict[str, Tuple[float, str]] = {}
_CUST_ID_KANTOR_LOCK = threading.Lock()
_CUST_ID_KANTOR_TTL_SECONDS = 600.0
_MAX_CUST_ID_CACHE_ENTRIES = 5000


def _get_cached_kantor_for_cust_id(id_pel: str) -> Optional[str]:
    if not id_pel:
        return None
    now = time.monotonic()
    with _CUST_ID_KANTOR_LOCK:
        hit = _CUST_ID_KANTOR_CACHE.get(id_pel)
        if hit and (now - hit[0]) < _CUST_ID_KANTOR_TTL_SECONDS:
            return hit[1]
        if hit:
            _CUST_ID_KANTOR_CACHE.pop(id_pel, None)
    return None


def _set_cached_kantor_for_cust_id(id_pel: str, kantor_kode: Optional[str]) -> None:
    k_clean = (kantor_kode or "").strip().lower()
    if not id_pel or not k_clean:
        return
    now = time.monotonic()
    with _CUST_ID_KANTOR_LOCK:
        _CUST_ID_KANTOR_CACHE[id_pel] = (now, k_clean)
        if len(_CUST_ID_KANTOR_CACHE) > _MAX_CUST_ID_CACHE_ENTRIES:
            cutoff = now - _CUST_ID_KANTOR_TTL_SECONDS
            for k, (ts, _) in list(_CUST_ID_KANTOR_CACHE.items()):
                if ts < cutoff:
                    _CUST_ID_KANTOR_CACHE.pop(k, None)


def invalidate_customer_kantor_cache() -> None:
    """Membersihkan cache routing id_pelanggan -> kantor."""
    with _CUST_ID_KANTOR_LOCK:
        _CUST_ID_KANTOR_CACHE.clear()


class PortalCustomerService:

    @staticmethod
    def get_customer_by_id(
        id_pel: str,
        db: Optional[Session] = None,
        hint_kantor: Optional[str] = None
    ) -> Tuple[Optional[Pelanggan], Optional[Session]]:
        """
        Mencari data pelanggan dengan mekanisme multi-tenant lookup:
        1. Cek pada session `db` yang diberikan
        2. Cek pada tenant session sesuai `hint_kantor` jika ada
        3. Cek cache routing in-memory TTL (id_pelanggan -> kantor)
        4. Fallback scan paralel lintas database tenant kantor (menutup session worker di dalam worker)
        Mengembalikan tuple: (Pelanggan, TargetSession).
        """
        if not id_pel:
            return None, None

        if db:
            pelanggan = db.query(Pelanggan).filter(Pelanggan.id_pelanggan == id_pel).first()
            if pelanggan:
                _set_cached_kantor_for_cust_id(id_pel, getattr(pelanggan, "kantor", None) or hint_kantor)
                return pelanggan, db

        tried_kantors = set()
        hint_clean = (hint_kantor or "").strip().lower()
        if hint_clean:
            tried_kantors.add(hint_clean)
            t_db = None
            try:
                t_db = TenantDatabaseManager.get_tenant_session(hint_clean)
                pelanggan = t_db.query(Pelanggan).filter(Pelanggan.id_pelanggan == id_pel).first()
                if pelanggan:
                    _set_cached_kantor_for_cust_id(id_pel, getattr(pelanggan, "kantor", None) or hint_clean)
                    return pelanggan, t_db
                t_db.close()
            except Exception as e:
                if t_db is not None:
                    t_db.close()
                logger.debug(f"Gagal kueri tenant hint {hint_clean}: {e}")

        cached_kantor = _get_cached_kantor_for_cust_id(id_pel)
        if cached_kantor and cached_kantor not in tried_kantors:
            tried_kantors.add(cached_kantor)
            c_db = None
            try:
                c_db = TenantDatabaseManager.get_tenant_session(cached_kantor)
                pelanggan = c_db.query(Pelanggan).filter(Pelanggan.id_pelanggan == id_pel).first()
                if pelanggan:
                    _set_cached_kantor_for_cust_id(id_pel, getattr(pelanggan, "kantor", None) or cached_kantor)
                    return pelanggan, c_db
                c_db.close()
            except Exception as e:
                if c_db is not None:
                    c_db.close()
                logger.debug(f"Gagal kueri tenant cache {cached_kantor}: {e}")

        remaining_kantors = [k for k in get_all_kantor_codes() if k and k not in tried_kantors]
        if not remaining_kantors:
            return None, None

        def _probe_cust_id(k_code: str) -> Optional[str]:
            k_db = None
            try:
                k_db = TenantDatabaseManager.get_tenant_session(k_code)
                row = k_db.query(Pelanggan.id_pelanggan).filter(Pelanggan.id_pelanggan == id_pel).first()
                return k_code if row else None
            except Exception as e:
                logger.debug(f"Gagal kueri tenant {k_code}: {e}")
                return None
            finally:
                if k_db is not None:
                    k_db.close()

        winning_kantor: Optional[str] = None
        if len(remaining_kantors) == 1:
            winning_kantor = _probe_cust_id(remaining_kantors[0])
        else:
            with ThreadPoolExecutor(max_workers=min(8, len(remaining_kantors))) as executor:
                futures = [executor.submit(_probe_cust_id, k) for k in remaining_kantors]
                for fut in as_completed(futures):
                    res_k = fut.result()
                    if res_k and not winning_kantor:
                        winning_kantor = res_k

        if winning_kantor:
            k_db = None
            try:
                k_db = TenantDatabaseManager.get_tenant_session(winning_kantor)
                p_found = k_db.query(Pelanggan).filter(Pelanggan.id_pelanggan == id_pel).first()
                if p_found:
                    _set_cached_kantor_for_cust_id(id_pel, getattr(p_found, "kantor", None) or winning_kantor)
                    return p_found, k_db
                k_db.close()
            except Exception as e:
                if k_db is not None:
                    k_db.close()
                logger.debug(f"Gagal buka session tenant pemenang {winning_kantor}: {e}")

        return None, None

    @staticmethod
    def get_default_modem_credentials(db: Session) -> List[Tuple[str, str]]:
        """
        Mengambil default modem credentials dari tabel system_settings.
        """
        setting = db.query(SystemSetting).filter(
            SystemSetting.key_name == "default_modem_credentials"
        ).first()

        default_creds = []
        if setting and setting.value_text:
            try:
                raw_creds = json.loads(setting.value_text)
                if isinstance(raw_creds, list):
                    for item in raw_creds:
                        if isinstance(item, dict):
                            default_creds.append((item.get("username", ""), item.get("password", "")))
            except Exception:
                default_creds = []
        return default_creds

    @staticmethod
    def get_latest_signal_log(db: Session, id_pel: str) -> Optional[LogPerformaONT]:
        """
        Mengambil log performa ONT terakhir dari pelanggan tertentu.
        """
        return db.query(LogPerformaONT).filter(
            LogPerformaONT.id_pelanggan == id_pel
        ).order_by(LogPerformaONT.waktu_cek.desc()).first()

    @staticmethod
    def _clear_fcm_token_from_other_customers(
        token: str,
        exclude_cust_id: Optional[str] = None,
        db: Optional[Session] = None
    ) -> None:
        """
        Membersihkan token FCM yang sama dari akun pelanggan lain (lintas tenant)
        agar satu perangkat HP hanya terikat ke satu akun pelanggan aktif.
        """
        clean_token = (token or "").strip()
        if not clean_token:
            return

        token_hash = _hash_fcm_token(clean_token)

        def _clear_in_session(session: Session) -> None:
            try:
                base_filters = [Pelanggan.fcm_token_hash == token_hash]
                if exclude_cust_id:
                    base_filters.append(Pelanggan.id_pelanggan != exclude_cust_id)

                # SELECT tanpa kunci dulu agar tidak menahan row lock saat token tidak ada
                exists_id = session.query(Pelanggan.id_pelanggan).filter(*base_filters).limit(1).scalar()
                if exists_id is None:
                    return

                session.query(Pelanggan).filter(*base_filters).update(
                    {"fcm_token": None, "fcm_token_hash": None},
                    synchronize_session=False
                )
                session.commit()
            except Exception:
                session.rollback()
                raise

        if db is not None:
            try:
                _clear_in_session(db)
            except Exception as e:
                logger.warning(f"FCM: Gagal membersihkan token duplikat di DB utama: {e}")

        db_name_of_session = None
        if db is not None:
            try:
                db_name_of_session = db.get_bind().url.database
            except Exception:
                db_name_of_session = None

        for k_code in get_all_kantor_codes():
            if db_name_of_session and sanitize_db_name(k_code) == db_name_of_session:
                continue
            k_db = None
            try:
                k_db = TenantDatabaseManager.get_tenant_session(k_code)
                _clear_in_session(k_db)
            except Exception as e:
                logger.warning(f"FCM: Gagal membersihkan token duplikat di tenant {k_code}: {e}")
            finally:
                if k_db is not None:
                    k_db.close()

    @staticmethod
    def reassign_fcm_token(
        cust_id: str,
        token: str,
        db: Optional[Session] = None,
        hint_kantor: Optional[str] = None
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Mengikat token FCM perangkat ke akun pelanggan aktif sambil mencabut
        token tersebut dari akun pelanggan lain yang sebelumnya memakai perangkat sama.
        """
        if not cust_id or not token:
            return False, None, None

        PortalCustomerService._clear_fcm_token_from_other_customers(
            token=token,
            exclude_cust_id=cust_id,
            db=db
        )

        cust, target_db = PortalCustomerService.get_customer_by_id(
            cust_id,
            db=db,
            hint_kantor=hint_kantor
        )
        if not cust or not target_db:
            return False, None, None

        try:
            cust.fcm_token = token
            cust.fcm_token_hash = _hash_fcm_token(token)
            target_db.commit()
            return True, cust.nama, cust.kantor or hint_kantor
        finally:
            if target_db != db:
                target_db.close()

    @staticmethod
    def clear_fcm_token_on_logout(
        cust_id: str,
        platform: str = "WEB",
        fcm_token: Optional[str] = None,
        db: Optional[Session] = None,
        hint_kantor: Optional[str] = None
    ) -> None:
        """
        Menghapus token FCM saat pelanggan logout dari aplikasi Android (APP)
        atau saat token perangkat dikirim eksplisit, tanpa memutus token Android
        jika pelanggan hanya logout dari Web Browser.
        """
        clean_platform = (platform or "WEB").upper().strip()
        clean_token = (fcm_token or "").strip()

        if not clean_token and clean_platform != "APP":
            return

        if clean_token:
            PortalCustomerService._clear_fcm_token_from_other_customers(
                token=clean_token,
                exclude_cust_id=None,
                db=db
            )

        if cust_id:
            cust, target_db = PortalCustomerService.get_customer_by_id(
                cust_id,
                db=db,
                hint_kantor=hint_kantor
            )
            if cust and target_db:
                try:
                    if clean_platform == "APP" or (clean_token and cust.fcm_token == clean_token):
                        cust.fcm_token = None
                        cust.fcm_token_hash = None
                        target_db.commit()
                finally:
                    if target_db != db:
                        target_db.close()

    @staticmethod
    def save_speedtest_results(
        db: Session,
        id_pelanggan: str,
        download: Optional[float] = None,
        upload: Optional[float] = None,
        ping: Optional[float] = None,
        jitter: Optional[float] = None
    ) -> Optional[Pelanggan]:
        """
        Menyimpan metrik pengujian kecepatan ke data pelanggan.
        """
        pel = db.query(Pelanggan).filter(Pelanggan.id_pelanggan == id_pelanggan).first()
        if not pel:
            return None

        if download is not None:
            pel.last_speed_download = round(float(download), 2)
        if upload is not None:
            pel.last_speed_upload = round(float(upload), 2)
        if ping is not None:
            pel.last_speed_ping = round(float(ping), 2)
        if jitter is not None:
            pel.last_speed_jitter = round(float(jitter), 2)

        from app.core.timezone import get_now_wib
        pel.last_speed_test_at = get_now_wib()
        db.commit()
        db.refresh(pel)
        return pel
