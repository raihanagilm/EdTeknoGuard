import logging
import math
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.security import create_session_token, verify_password
from app.core.timezone import get_now_wib
from app.db.models import User

logger = logging.getLogger("auth")


def _naive_wib_now() -> datetime:
    return get_now_wib().replace(tzinfo=None)


class AuthService:
    MAX_FAILED_ATTEMPTS = 5
    LOCKOUT_MINUTES = 15

    @staticmethod
    def ensure_lockout_columns(bind_engine) -> None:
        """Tambahkan kolom account lockout pada tabel users secara idempoten jika belum ada."""
        try:
            inspector = inspect(bind_engine)
            if "users" not in inspector.get_table_names():
                return
            existing = {col["name"] for col in inspector.get_columns("users")}
            with bind_engine.begin() as conn:
                if "failed_login_attempts" not in existing:
                    conn.execute(
                        text("ALTER TABLE users ADD COLUMN failed_login_attempts INTEGER NOT NULL DEFAULT 0")
                    )
                    logger.info("Schema users: kolom failed_login_attempts berhasil ditambahkan.")
                if "locked_until" not in existing:
                    conn.execute(
                        text("ALTER TABLE users ADD COLUMN locked_until DATETIME NULL")
                    )
                    logger.info("Schema users: kolom locked_until berhasil ditambahkan.")
        except Exception as exc:
            logger.warning(f"Gagal memeriksa/menambahkan kolom lockout tabel users: {exc}")

    @classmethod
    def authenticate_with_lockout(
        cls, db: Session, username: str, password: str
    ) -> Dict[str, Any]:
        """Validasi kredensial admin dengan proteksi account lockout per username."""
        user = db.query(User).filter(User.username == username, User.is_active == True).first()
        if not user:
            return {"status": "invalid"}

        now = _naive_wib_now()
        locked_until = getattr(user, "locked_until", None)
        if locked_until is not None:
            locked_naive = locked_until.replace(tzinfo=None) if getattr(locked_until, "tzinfo", None) else locked_until
            if locked_naive > now:
                remaining_sec = max(1, (locked_naive - now).total_seconds())
                return {
                    "status": "locked",
                    "remaining_minutes": max(1, math.ceil(remaining_sec / 60)),
                    "user": user,
                }
            # Masa kunci sudah berakhir: bersihkan sebelum memverifikasi ulang
            user.locked_until = None
            user.failed_login_attempts = 0

        if verify_password(password, user.hashed_password):
            if (getattr(user, "failed_login_attempts", 0) or 0) > 0 or getattr(user, "locked_until", None) is not None:
                user.failed_login_attempts = 0
                user.locked_until = None
                db.commit()
            token = create_session_token(
                user.username,
                role=user.role,
                nama_karyawan=user.nama_karyawan,
                allowed_kantor=user.allowed_kantor_list,
                user_id=user.id,
            )
            return {"status": "ok", "token": token, "user": user}

        attempts = int(getattr(user, "failed_login_attempts", 0) or 0) + 1
        user.failed_login_attempts = attempts
        if attempts >= cls.MAX_FAILED_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=cls.LOCKOUT_MINUTES)
            db.commit()
            return {
                "status": "locked",
                "remaining_minutes": cls.LOCKOUT_MINUTES,
                "user": user,
            }

        db.commit()
        return {"status": "invalid", "remaining_attempts": cls.MAX_FAILED_ATTEMPTS - attempts}

    @classmethod
    def authenticate(cls, db: Session, username: str, password: str) -> Optional[Tuple[str, User]]:
        """Validasi kredensial user dari database dan kembalikan (token_sesi, objek_user) jika valid."""
        result = cls.authenticate_with_lockout(db, username, password)
        if result.get("status") == "ok":
            return result["token"], result["user"]
        return None
