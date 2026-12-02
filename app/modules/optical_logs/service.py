from datetime import datetime, timedelta
import threading
import time
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, func, desc, case

from app.core.timezone import get_now_wib
from app.core.tenant_database import sanitize_db_name
from app.db.models import LogPerformaONT, Pelanggan, PerangkatONT

_OPTICAL_LOGS_CACHE: Dict[Tuple, Tuple[float, Any]] = {}
_OPTICAL_LOGS_CACHE_LOCK = threading.Lock()
_OPTICAL_LOGS_CACHE_TTL = 15.0


def _is_mysql_session(db: Session) -> bool:
    try:
        bind = db.get_bind()
        return getattr(getattr(bind, "dialect", None), "name", "") == "mysql"
    except Exception:
        return False


def _get_db_name(db: Session) -> str:
    try:
        bind = db.get_bind()
        return str(getattr(getattr(bind, "url", None), "database", "") or "")
    except Exception:
        return ""


def _cache_get(key: Tuple) -> Any:
    now = time.monotonic()
    with _OPTICAL_LOGS_CACHE_LOCK:
        hit = _OPTICAL_LOGS_CACHE.get(key)
        if hit and (now - hit[0]) < _OPTICAL_LOGS_CACHE_TTL:
            return hit[1]
        if hit:
            _OPTICAL_LOGS_CACHE.pop(key, None)
    return None


def _cache_set(key: Tuple, value: Any) -> None:
    now = time.monotonic()
    with _OPTICAL_LOGS_CACHE_LOCK:
        if len(_OPTICAL_LOGS_CACHE) > 512:
            cutoff = now - _OPTICAL_LOGS_CACHE_TTL
            for k, (ts, _) in list(_OPTICAL_LOGS_CACHE.items()):
                if ts < cutoff:
                    _OPTICAL_LOGS_CACHE.pop(k, None)
        _OPTICAL_LOGS_CACHE[key] = (now, value)


class LogsMgmtService:

    @staticmethod
    def get_min_date(db: Session) -> str:
        earliest = db.query(LogPerformaONT.waktu_cek).order_by(LogPerformaONT.waktu_cek.asc()).first()
        if earliest and earliest[0]:
            return earliest[0].strftime("%Y-%m-%d")
        return "2026-09-01"

    @staticmethod
    def get_logs(
        db: Session,
        q: Optional[str] = None,
        status: Optional[str] = None,
        range_type: str = "today",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        sort_by: Optional[str] = "waktu_cek",
        sort_dir: str = "desc",
        page: int = 1,
        limit: int = 15,
        kantor: Optional[str] = None,
        allowed_kantor: Optional[List[str]] = None
    ) -> Tuple[int, List[Dict[str, Any]], Dict[str, Any]]:
        use_cache = _is_mysql_session(db)
        db_name = _get_db_name(db)
        clean_q = (q or "").strip()
        clean_status = status if (status and status != "Semua Status") else None
        allowed_tuple = tuple(sorted(allowed_kantor or []))

        # Tentukan rentang waktu sekali saja
        now = get_now_wib()
        time_filters = []
        if range_type == "today":
            cutoff = datetime(now.year, now.month, now.day)
            time_filters.append(LogPerformaONT.waktu_cek >= cutoff)
        elif range_type == "7d":
            cutoff = now - timedelta(days=7)
            time_filters.append(LogPerformaONT.waktu_cek >= cutoff)
        elif range_type == "30d":
            cutoff = now - timedelta(days=30)
            time_filters.append(LogPerformaONT.waktu_cek >= cutoff)
        elif start_date and end_date:
            try:
                s_dt = datetime.strptime(start_date, "%Y-%m-%d")
                e_dt = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
                time_filters.append(LogPerformaONT.waktu_cek >= s_dt)
                time_filters.append(LogPerformaONT.waktu_cek < e_dt)
            except ValueError:
                pass

        # Cek apakah session sudah terisolasi pada DB tenant yang persis sama dengan filter kantor
        is_single_tenant_match = False
        if kantor and kantor != "all" and db_name:
            try:
                is_single_tenant_match = (sanitize_db_name(kantor) == db_name)
            except Exception:
                is_single_tenant_match = False
        elif (not kantor or kantor == "all") and not allowed_kantor:
            is_single_tenant_match = True

        # 1. Summary berdasarkan rentang tanggal & kantor (di-cache 15 detik pada MySQL)
        summary_cache_key = ("summary", db_name, kantor or "all", allowed_tuple, range_type, start_date or "", end_date or "")
        summary = _cache_get(summary_cache_key) if use_cache else None
        if summary is None:
            if is_single_tenant_match:
                sum_q = db.query(
                    func.count(LogPerformaONT.id),
                    func.sum(case((LogPerformaONT.status_koneksi == 'NORMAL', 1), else_=0)),
                    func.sum(case((LogPerformaONT.status_koneksi == 'WARNING', 1), else_=0)),
                    func.sum(case((LogPerformaONT.status_koneksi == 'CRITICAL', 1), else_=0)),
                    func.sum(case((LogPerformaONT.status_koneksi == 'LOS', 1), else_=0)),
                )
                if time_filters:
                    sum_q = sum_q.filter(*time_filters)
            else:
                sum_q = db.query(
                    func.count(LogPerformaONT.id),
                    func.sum(case((LogPerformaONT.status_koneksi == 'NORMAL', 1), else_=0)),
                    func.sum(case((LogPerformaONT.status_koneksi == 'WARNING', 1), else_=0)),
                    func.sum(case((LogPerformaONT.status_koneksi == 'CRITICAL', 1), else_=0)),
                    func.sum(case((LogPerformaONT.status_koneksi == 'LOS', 1), else_=0)),
                ).join(Pelanggan, LogPerformaONT.id_pelanggan == Pelanggan.id_pelanggan)
                if kantor and kantor != "all":
                    sum_q = sum_q.filter(Pelanggan.kantor == kantor)
                elif allowed_kantor:
                    sum_q = sum_q.filter(Pelanggan.kantor.in_(allowed_kantor))
                if time_filters:
                    sum_q = sum_q.filter(*time_filters)

            summary_stats = sum_q.first()
            summary = {
                "total_records": int((summary_stats[0] if summary_stats else 0) or 0),
                "normal": int((summary_stats[1] if summary_stats else 0) or 0),
                "warning": int((summary_stats[2] if summary_stats else 0) or 0),
                "critical": int((summary_stats[3] if summary_stats else 0) or 0),
                "los": int((summary_stats[4] if summary_stats else 0) or 0),
            }
            if use_cache:
                _cache_set(summary_cache_key, summary)

        # 2. Total count terfilter (di-cache 15 detik pada MySQL; tanpa query tambahan bila tanpa filter status & search)
        total_cache_key = ("total", db_name, kantor or "all", allowed_tuple, range_type, start_date or "", end_date or "", clean_status or "", clean_q.lower())
        total_count = _cache_get(total_cache_key) if use_cache else None
        if total_count is None:
            if not clean_status and not clean_q:
                total_count = summary["total_records"]
            elif not clean_q and clean_status in ("NORMAL", "WARNING", "CRITICAL", "LOS"):
                total_count = summary[clean_status.lower()]
            else:
                cnt_q = db.query(func.count(LogPerformaONT.id)).join(
                    Pelanggan, LogPerformaONT.id_pelanggan == Pelanggan.id_pelanggan
                )
                if clean_q:
                    cnt_q = cnt_q.outerjoin(PerangkatONT, Pelanggan.id_pelanggan == PerangkatONT.id_pelanggan)
                if kantor and kantor != "all":
                    cnt_q = cnt_q.filter(Pelanggan.kantor == kantor)
                elif allowed_kantor:
                    cnt_q = cnt_q.filter(Pelanggan.kantor.in_(allowed_kantor))
                if time_filters:
                    cnt_q = cnt_q.filter(*time_filters)
                if clean_status:
                    cnt_q = cnt_q.filter(LogPerformaONT.status_koneksi == clean_status)
                if clean_q:
                    search_pattern = f"%{clean_q}%"
                    cnt_q = cnt_q.filter(
                        or_(
                            Pelanggan.nama.ilike(search_pattern),
                            Pelanggan.id_pelanggan.ilike(search_pattern),
                            Pelanggan.pop.ilike(search_pattern),
                            PerangkatONT.ip_router.ilike(search_pattern),
                            PerangkatONT.ip_ont.ilike(search_pattern),
                            LogPerformaONT.status_koneksi.ilike(search_pattern),
                        )
                    )
                total_count = int(cnt_q.scalar() or 0)
            if use_cache:
                _cache_set(total_cache_key, total_count)

        offset = (page - 1) * limit
        is_asc = (sort_dir or "desc").lower() == "asc"

        # 3. Deferred join: jika sort berdasarkan waktu_cek & tanpa pencarian teks, ambil ID halaman dari indeks waktu_cek dulu
        if (sort_by or "waktu_cek") == "waktu_cek" and not clean_q and is_single_tenant_match:
            id_q = db.query(LogPerformaONT.id)
            if time_filters:
                id_q = id_q.filter(*time_filters)
            if clean_status:
                id_q = id_q.filter(LogPerformaONT.status_koneksi == clean_status)
            order_expr = LogPerformaONT.waktu_cek.asc() if is_asc else LogPerformaONT.waktu_cek.desc()
            page_ids = [r[0] for r in id_q.order_by(order_expr, LogPerformaONT.id.asc() if is_asc else LogPerformaONT.id.desc()).offset(offset).limit(limit).all()]

            if not page_ids:
                rows = []
            else:
                fetched = (
                    db.query(LogPerformaONT, Pelanggan)
                    .join(Pelanggan, LogPerformaONT.id_pelanggan == Pelanggan.id_pelanggan)
                    .options(joinedload(Pelanggan.perangkat))
                    .filter(LogPerformaONT.id.in_(page_ids))
                    .all()
                )
                row_map = {log_entry.id: (log_entry, cust) for log_entry, cust in fetched}
                rows = [row_map[lid] for lid in page_ids if lid in row_map]
        else:
            query = (
                db.query(LogPerformaONT, Pelanggan)
                .join(Pelanggan, LogPerformaONT.id_pelanggan == Pelanggan.id_pelanggan)
                .outerjoin(PerangkatONT, Pelanggan.id_pelanggan == PerangkatONT.id_pelanggan)
                .options(joinedload(Pelanggan.perangkat))
            )
            if kantor and kantor != "all":
                query = query.filter(Pelanggan.kantor == kantor)
            elif allowed_kantor:
                query = query.filter(Pelanggan.kantor.in_(allowed_kantor))
            if time_filters:
                query = query.filter(*time_filters)
            if clean_status:
                query = query.filter(LogPerformaONT.status_koneksi == clean_status)
            if clean_q:
                search_pattern = f"%{clean_q}%"
                query = query.filter(
                    or_(
                        Pelanggan.nama.ilike(search_pattern),
                        Pelanggan.id_pelanggan.ilike(search_pattern),
                        Pelanggan.pop.ilike(search_pattern),
                        PerangkatONT.ip_router.ilike(search_pattern),
                        PerangkatONT.ip_ont.ilike(search_pattern),
                        LogPerformaONT.status_koneksi.ilike(search_pattern),
                    )
                )

            effective_ip = func.coalesce(PerangkatONT.ip_router, PerangkatONT.ip_ont)
            sort_column_map = {
                "waktu_cek": LogPerformaONT.waktu_cek,
                "id_pelanggan": Pelanggan.id_pelanggan,
                "nama": Pelanggan.nama,
                "pop": Pelanggan.pop,
                "ip_router": effective_ip,
                "jenis_modem": PerangkatONT.jenis_modem,
                "rx_power": LogPerformaONT.rx_power,
                "suhu_ont": LogPerformaONT.suhu_ont,
                "latency_ms": LogPerformaONT.latency_ms,
                "status_koneksi": LogPerformaONT.status_koneksi,
            }
            col = sort_column_map.get(sort_by, LogPerformaONT.waktu_cek)
            query = query.order_by(col.asc() if is_asc else col.desc())
            rows = query.offset(offset).limit(limit).all()

        data = []
        for log_entry, cust in rows:
            ip_val = cust.ip_router or cust.ip_ont or (cust.perangkat.ip_ont if cust.perangkat else None)
            data.append({
                "id": log_entry.id,
                "waktu_cek": log_entry.waktu_cek.strftime("%Y-%m-%d %H:%M:%S"),
                "id_pelanggan": cust.id_pelanggan,
                "nama": cust.nama,
                "pop": cust.pop,
                "ip_router": ip_val,
                "ip_ont": cust.ip_ont,
                "jenis_modem": cust.jenis_modem,
                "rx_power": float(log_entry.rx_power) if log_entry.rx_power is not None else None,
                "suhu_ont": float(log_entry.suhu_ont) if log_entry.suhu_ont is not None else None,
                "uptime": log_entry.uptime,
                "latency_ms": log_entry.latency_ms,
                "status_koneksi": log_entry.status_koneksi,
                "kantor": getattr(cust, "kantor", "cabang") or "cabang",
                "keterangan": log_entry.keterangan,
            })

        return total_count, data, summary
