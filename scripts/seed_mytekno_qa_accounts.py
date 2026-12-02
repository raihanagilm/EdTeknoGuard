#!/usr/bin/env python3
"""
Seeder idempoten 3 akun QA MyTekno (Kantor Tengaran / edtekno_tengaran):
1. CUST-TEN-10-10-2-51 (08882525556): Budi Santoso - Belum Lunas (NB #119) + ONT fisik 10.10.2.51
2. CUST-TEN-QA-CLEAR   (08882525557): Budi Santoso (Lunas) - Belum Ada Tagihan (NB #15) + SSID AndroidWifi
3. CUST-TEN-QA-OVERDUE (08882525558): Budi Santoso (Telat Bayar) - Overdue (NB #20)
"""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv
load_dotenv(ROOT_DIR / ".env")

from app.core.tenant_database import TenantDatabaseManager
from app.core.timezone import get_now_wib
from app.db.models import (
    AlertLog,
    KuotaPelanggan,
    LogKuotaHarian,
    LogPerformaONT,
    Paket,
    Pelanggan,
    PerangkatONT,
    PerangkatTerhubung,
    TiketKendala,
)
from app.portal.core.security import get_password_hash


QA_ACCOUNTS = [
    {
        "id_pelanggan": "CUST-TEN-10-10-2-51",
        "nama": "Budi Santoso",
        "no_hp": "08882525556",
        "alamat": "Jl. Raya Tengaran No. 12, Kec. Tengaran",
        "paket": "Paket 20 Mbps",
        "billing_mode": "pascabayar",
        "network_bill_id": "119",
        "status_pembayaran": "BELUM_BAYAR",
        "total_tagihan": 100000,
        "periode_tagihan": "2026-11",
        "jatuh_tempo": date(2026, 12, 25),
        "is_overdue": False,
        "is_monitored": True,
        "preserve_ont": True,
        "ip_router": "10.10.2.51",
        "mac_address": "94:BF:80:34:59:4C",
        "nama_wifi": "NOC ROOM",
        "speed": (18.45, 9.20, 14, 3),
        "rx_power": -14.15,
        "kuota_gb": 86.40,
        "ticket": {
            "id_tiket": "tkt202611283995",
            "kategori": "Sinyal WiFi Lemah",
            "deskripsi": "Sinyal WiFi di kamar belakang agak lambat saat malam hari (10.10.2.51).",
            "status": "MENUNGGU",
            "catatan_teknisi": None,
        },
        "alert": {
            "tipe_alert": "TAGIHAN_REMINDER",
            "pesan": "Tagihan internet periode November 2026 sebesar Rp 100.000 telah terbit (jatuh tempo 25 Des 2026).",
        },
    },
    {
        "id_pelanggan": "CUST-TEN-QA-CLEAR",
        "nama": "Budi Santoso (Lunas)",
        "no_hp": "08882525557",
        "alamat": "Jl. Raya Tengaran No. 14, Kec. Tengaran",
        "paket": "Paket 20 Mbps",
        "billing_mode": "pascabayar",
        "network_bill_id": "15",
        "status_pembayaran": "LUNAS",
        "total_tagihan": 0,
        "periode_tagihan": None,
        "jatuh_tempo": None,
        "is_overdue": False,
        "is_monitored": False,
        "preserve_ont": False,
        "ip_router": "10.10.2.52",
        "mac_address": "94:BF:80:34:59:4D",
        "nama_wifi": "AndroidWifi",
        "speed": (19.60, 10.15, 11, 2),
        "rx_power": -15.20,
        "kuota_gb": 64.20,
        "ticket": {
            "id_tiket": "tkt202611201102",
            "kategori": "Cek Perangkat",
            "deskripsi": "Pengecekan rutin kualitas kabel optik rumah.",
            "status": "SELESAI",
            "catatan_teknisi": "Redaman optik normal -15.20 dBm, layanan optimal.",
        },
        "alert": {
            "tipe_alert": "INFO",
            "pesan": "Pembayaran tagihan periode sebelumnya telah lunas. Layanan internet Anda aktif normal.",
        },
    },
    {
        "id_pelanggan": "CUST-TEN-QA-OVERDUE",
        "nama": "Budi Santoso (Telat Bayar)",
        "no_hp": "08882525558",
        "alamat": "Jl. Raya Tengaran No. 16, Kec. Tengaran",
        "paket": "Paket 20 Mbps",
        "billing_mode": "pascabayar",
        "network_bill_id": "20",
        "status_pembayaran": "OVERDUE",
        "total_tagihan": 150000,
        "periode_tagihan": "2026-09",
        "jatuh_tempo": date(2026, 10, 25),
        "is_overdue": True,
        "is_monitored": False,
        "preserve_ont": False,
        "ip_router": "10.10.2.53",
        "mac_address": "94:BF:80:34:59:4E",
        "nama_wifi": "NOC ROOM",
        "speed": (17.80, 8.90, 18, 4),
        "rx_power": -16.40,
        "kuota_gb": 52.80,
        "ticket": {
            "id_tiket": "tkt202611251103",
            "kategori": "Koneksi Lambat",
            "deskripsi": "Konfirmasi perpanjangan jatuh tempo tagihan bulan berjalan.",
            "status": "DIPROSES",
            "catatan_teknisi": "Sedang ditindaklanjuti oleh admin cabang Tengaran.",
        },
        "alert": {
            "tipe_alert": "TAGIHAN_REMINDER",
            "pesan": "Tagihan internet periode September 2026 (Rp 150.000) telah melewati jatuh tempo 25 Okt 2026. Segera lakukan pembayaran.",
        },
    },
]


def _ensure_paket(db, nama: str) -> None:
    if not db.query(Paket).filter(Paket.nama == nama).first():
        db.add(Paket(nama=nama, kecepatan_mbps=20, harga=200000, deskripsi="Paket Reguler 20 Mbps"))
        db.flush()


def _upsert_customer(db, spec: dict, now: datetime) -> Pelanggan:
    pid = spec["id_pelanggan"]
    cust = db.query(Pelanggan).filter(Pelanggan.id_pelanggan == pid).first()
    if not cust:
        cust = Pelanggan(id_pelanggan=pid, nama=spec["nama"], created_at=now)
        db.add(cust)

    cust.nama = spec["nama"]
    cust.no_hp = spec["no_hp"]
    cust.alamat = spec["alamat"]
    cust.pop = "Tengaran"
    cust.kantor = "tengaran"
    cust.paket = spec["paket"]
    cust.is_active = True
    cust.is_monitored = spec["is_monitored"]
    cust.status_lease = "bound"
    cust.status_isolir = False
    cust.status_verifikasi = "TERVERIFIKASI"
    cust.lokasi_gps = cust.lokasi_gps or "-7.387220, 110.517022"
    cust.password_portal = spec["no_hp"]
    cust.password_hash = get_password_hash(spec["no_hp"])
    cust.billing_mode = spec["billing_mode"]
    cust.network_bill_id = spec["network_bill_id"]
    cust.status_pembayaran = spec["status_pembayaran"]
    cust.total_tagihan = spec["total_tagihan"]
    cust.periode_tagihan = spec["periode_tagihan"]
    cust.jatuh_tempo = spec["jatuh_tempo"]
    cust.is_overdue = spec["is_overdue"]
    cust.billing_cache_json = None
    cust.last_billing_sync = now
    dl, ul, ping, jitter = spec["speed"]
    cust.last_speed_download = dl
    cust.last_speed_upload = ul
    cust.last_speed_ping = ping
    cust.last_speed_jitter = jitter
    cust.last_speed_test_at = now
    db.flush()
    return cust


def _upsert_ont_and_children(db, spec: dict, now: datetime) -> None:
    pid = spec["id_pelanggan"]
    ont = db.query(PerangkatONT).filter(PerangkatONT.id_pelanggan == pid).first()
    if not ont:
        ont = PerangkatONT(
            id_pelanggan=pid,
            ip_router=spec["ip_router"],
            ip_ont=spec["ip_router"],
            jenis_modem="F663NV3A",
            mac_address=spec["mac_address"],
            nama_wifi=spec["nama_wifi"],
            password_wifi="12345679",
            user_admin="superadmin",
            pass_admin="suportadmin",
            status_kredensial="VALID",
            redaman_baseline=spec["rx_power"],
        )
        db.add(ont)
    elif not spec["preserve_ont"]:
        ont.ip_router = spec["ip_router"]
        ont.ip_ont = spec["ip_router"]
        ont.mac_address = spec["mac_address"]
        ont.nama_wifi = spec["nama_wifi"]
        ont.password_wifi = "12345679"
        ont.status_kredensial = "VALID"
        ont.redaman_baseline = spec["rx_power"]

    # Log performa ONT (pastikan minimal ada 1 log NORMAL jika belum ada atau bukan akun fisik)
    if not spec["preserve_ont"]:
        has_log = db.query(LogPerformaONT).filter(LogPerformaONT.id_pelanggan == pid).first()
        if not has_log:
            db.add(LogPerformaONT(
                id_pelanggan=pid, waktu_cek=now, rx_power=spec["rx_power"],
                suhu_ont=55.0, uptime=86400, status_koneksi="NORMAL",
                latency_ms=14, keterangan="QA Seed: Pengecekan optik normal",
            ))

    # Kuota bulanan & harian 7 hari terakhir
    periode = now.strftime("%Y-%m")
    kuota = db.query(KuotaPelanggan).filter(
        KuotaPelanggan.id_pelanggan == pid, KuotaPelanggan.periode_bulan == periode
    ).first()
    if not kuota:
        kuota = KuotaPelanggan(id_pelanggan=pid, periode_bulan=periode)
        db.add(kuota)
    kuota.kuota_terpakai_gb = spec["kuota_gb"]
    kuota.kecepatan_paket = spec["paket"]
    kuota.download_bytes = int(spec["kuota_gb"] * 0.85 * (1024 ** 3))
    kuota.upload_bytes = int(spec["kuota_gb"] * 0.15 * (1024 ** 3))
    kuota.last_sync_mikrotik = now

    weights = [0.11, 0.14, 0.13, 0.16, 0.15, 0.17, 0.14]
    for idx, w in enumerate(weights):
        day_date = (now - timedelta(days=6 - idx)).date()
        daily = db.query(LogKuotaHarian).filter(
            LogKuotaHarian.id_pelanggan == pid, LogKuotaHarian.tanggal == day_date
        ).first()
        if not daily:
            gb_val = round(spec["kuota_gb"] * w * 0.35, 2)
            db.add(LogKuotaHarian(
                id_pelanggan=pid, tanggal=day_date, pemakaian_gb=gb_val,
                download_bytes=int(gb_val * 0.85 * (1024 ** 3)),
                upload_bytes=int(gb_val * 0.15 * (1024 ** 3)),
                last_raw_bytes=0,
            ))

    # Perangkat terhubung (minimal 2 untuk akun baru)
    if not db.query(PerangkatTerhubung).filter(PerangkatTerhubung.id_pelanggan == pid).first():
        suffix = pid[-2:] if pid[-2:].isdigit() else "55"
        for i, (host, ip_tail) in enumerate([("DESKTOP-6AM87SL", "2"), ("2107113SG", "3")]):
            db.add(PerangkatTerhubung(
                id_pelanggan=pid,
                mac_address=f"D6:CE:92:F0:{suffix}:0{i+1}",
                ip_address=f"192.168.1.{ip_tail}",
                hostname=host, tipe_koneksi="WIFI", ssid=spec["nama_wifi"],
                status="ONLINE", is_blocked=False, first_seen=now, last_seen=now,
            ))

    # Tiket kendala & notifikasi
    t_spec = spec["ticket"]
    if not db.query(TiketKendala).filter(TiketKendala.id_tiket == t_spec["id_tiket"]).first():
        db.add(TiketKendala(
            id_tiket=t_spec["id_tiket"], id_pelanggan=pid, kantor="tengaran",
            kategori=t_spec["kategori"], deskripsi=t_spec["deskripsi"],
            no_wa_pelapor=spec["no_hp"], redaman_saat_lapor=spec["rx_power"],
            status_ont_saat_lapor="NORMAL", status=t_spec["status"],
            catatan_teknisi=t_spec["catatan_teknisi"], created_at=now, updated_at=now,
        ))

    a_spec = spec["alert"]
    if not db.query(AlertLog).filter(
        AlertLog.id_pelanggan == pid, AlertLog.tipe_alert == a_spec["tipe_alert"]
    ).first():
        db.add(AlertLog(
            id_pelanggan=pid, tipe_alert=a_spec["tipe_alert"],
            rx_power=spec["rx_power"], pesan=a_spec["pesan"],
            target_recipients=spec["no_hp"], status_kirim="SENT", waktu_kirim=now,
        ))


def run_seed() -> None:
    now = get_now_wib()
    db = TenantDatabaseManager.get_tenant_session("tengaran")
    try:
        _ensure_paket(db, "Paket 20 Mbps")
        for spec in QA_ACCOUNTS:
            _upsert_customer(db, spec, now)
            _upsert_ont_and_children(db, spec, now)
        db.commit()
        print("SUCCESS: 3 QA accounts seeded in edtekno_tengaran.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
