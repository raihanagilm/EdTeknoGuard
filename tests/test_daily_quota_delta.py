from datetime import date, timedelta
from sqlalchemy import BigInteger, create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker


@compiles(BigInteger, "sqlite")
def _compile_bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"

from app.core.database import TenantBase
from app.core.timezone import get_now_wib
from app.db.models import KuotaPelanggan, LogKuotaHarian, Pelanggan
from app.portal.modules.quota.service import KuotaService
from app.services.mikrotik_service import MikroTikSyncService

GIB = 1024 ** 3


def _make_tenant_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    TenantBase.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return Session()


def test_daily_quota_records_delta_not_cumulative_and_handles_reboot():
    db = _make_tenant_db()
    try:
        cust = Pelanggan(id_pelanggan="PLG-TEST-01", nama="Uji Kuota", kantor="pusat")
        db.add(cust)
        db.commit()

        d1 = date(2026, 12, 18)
        d2 = date(2026, 12, 19)
        d3 = date(2026, 12, 20)

        # Hari 1 sync pertama (counter kumulatif 638 GB): mulai baseline 0.0 GB
        rec1 = MikroTikSyncService._update_daily_quota_log(db, "PLG-TEST-01", d1, int(100 * GIB), int(538 * GIB))
        db.commit()
        assert float(rec1.pemakaian_gb) == 0.0
        assert rec1.last_raw_bytes == int(638 * GIB)

        # Hari 1 sync kedua (+4.5 GB): pemakaian hari 1 jadi 4.5 GB
        rec1_b = MikroTikSyncService._update_daily_quota_log(db, "PLG-TEST-01", d1, int(100.5 * GIB), int(542 * GIB))
        db.commit()
        assert float(rec1_b.pemakaian_gb) == 4.5

        # Hari 2 sync pertama (counter naik dari 642.5 GB ke 652.1 GB): delta = 9.6 GB, BUKAN 652.1 GB
        rec2 = MikroTikSyncService._update_daily_quota_log(db, "PLG-TEST-01", d2, int(102.1 * GIB), int(550 * GIB))
        db.commit()
        assert float(rec2.pemakaian_gb) == 9.6

        # Hari 3 counter MikroTik reset setelah reboot (turun ke 6.2 GB): pemakaian hari 3 = 6.2 GB
        rec3 = MikroTikSyncService._update_daily_quota_log(db, "PLG-TEST-01", d3, int(1.2 * GIB), int(5 * GIB))
        db.commit()
        assert float(rec3.pemakaian_gb) == 6.2
    finally:
        db.close()


def test_portal_kuota_details_no_fake_15_percent_fallback():
    db = _make_tenant_db()
    try:
        now = get_now_wib()
        cust = Pelanggan(id_pelanggan="PLG-TEST-02", nama="Uji Fallback", kantor="pusat")
        kuota = KuotaPelanggan(
            id_pelanggan="PLG-TEST-02",
            periode_bulan=now.strftime("%Y-%m"),
            kuota_terpakai_gb=696.0,
            kecepatan_paket="20 Mbps",
        )
        yesterday = (now - timedelta(days=1)).date()
        log_y = LogKuotaHarian(
            id_pelanggan="PLG-TEST-02",
            tanggal=yesterday,
            pemakaian_gb=10.5,
            last_raw_bytes=int(690 * GIB),
        )
        db.add_all([cust, kuota, log_y])
        db.commit()

        result = KuotaService.get_kuota_details(db, "PLG-TEST-02")
        history = result["usage_history"]
        assert len(history) == 7
        assert history[-2]["pemakaian_gb"] == 10.5
        # Hari ini belum ada log -> harus 0.0, bukan 15% * 696 = 104.4
        assert history[-1]["pemakaian_gb"] == 0.0
    finally:
        db.close()


def test_monthly_quota_sums_only_current_month_deltas():
    db = _make_tenant_db()
    try:
        cust = Pelanggan(id_pelanggan="PLG-TEST-03", nama="Uji Bulanan", kantor="pusat")
        db.add(cust)
        db.add_all([
            LogKuotaHarian(id_pelanggan="PLG-TEST-03", tanggal=date(2026, 11, 30), pemakaian_gb=40.0, last_raw_bytes=int(400 * GIB)),
            LogKuotaHarian(id_pelanggan="PLG-TEST-03", tanggal=date(2026, 12, 1), pemakaian_gb=12.5, last_raw_bytes=int(412.5 * GIB)),
            LogKuotaHarian(id_pelanggan="PLG-TEST-03", tanggal=date(2026, 12, 2), pemakaian_gb=8.25, last_raw_bytes=int(420.75 * GIB)),
        ])
        db.commit()

        # Total Desember hanya 12.5 + 8.25 = 20.75 GB (30 Nov tidak ikut terhitung)
        dec_total = MikroTikSyncService._sum_monthly_quota_gb(db, "PLG-TEST-03", date(2026, 12, 2))
        assert dec_total == 20.75

        # Memasuki 1 Januari, total bulanan otomatis reset ke 0 sebelum ada log Januari
        jan_total = MikroTikSyncService._sum_monthly_quota_gb(db, "PLG-TEST-03", date(2027, 1, 1))
        assert jan_total == 0.0
    finally:
        db.close()
