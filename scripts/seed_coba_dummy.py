#!/usr/bin/env python3
"""
Seeder idempoten 3 akun dummy lokal (Coba 1, Coba 2, Coba 3) di kantor tengaran:
1. Coba 1 (08111111001) -> LUNAS, kuota kecil (42.5 GB)
2. Coba 2 (08111111002) -> BELUM_BAYAR, kuota besar (2088.1 GB -> 2.09 TB)
3. Coba 3 (08111111003) -> OVERDUE (Nunggak), kuota besar (1250.6 GB -> 1.25 TB)
"""
import json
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
    TiketKendala,
)
from app.portal.core.security import get_password_hash


COBA_ACCOUNTS = [
    {
        "id_pelanggan": "CUST-COBA-001",
        "nama": "Coba 1",
        "no_hp": "08111111001",
        "alamat": "Jl. Uji Coba Lokal No. 1, Tengaran",
        "paket": "Paket 20 Mbps",
        "billing_mode": "pascabayar",
        "status_pembayaran": "LUNAS",
        "total_tagihan": 0,
        "periode_tagihan": "2026-12",
        "jatuh_tempo": None,
        "is_overdue": False,
        "ip_router": "10.10.99.1",
        "mac_address": "AA:BB:CC:00:00:01",
        "nama_wifi": "WiFi-Coba-1",
        "speed": (19.4, 9.8, 12, 2),
        "rx_power": -15.40,
        "suhu_ont": 44.0,
        "status_koneksi": "NORMAL",
        "kuota_gb": 42.5,
        "daily_gb": [4.2, 6.8, 5.1, 7.4, 6.0, 5.5, 7.5],
        "billing_cache": {
            "ok": True,
            "va_state": "clear",
            "billing_mode": "pascabayar",
            "package_speed": "Paket 20 Mbps",
            "next_bill": None,
            "unpaid": [],
            "unpaid_total": 0,
            "channels": [],
        },
        "ticket": None,
        "alert": {
            "tipe_alert": "INFO",
            "pesan": "Tagihan internet bulan ini sudah lunas. Layanan aktif normal.",
        },
    },
    {
        "id_pelanggan": "CUST-COBA-002",
        "nama": "Coba 2",
        "no_hp": "08111111002",
        "alamat": "Jl. Uji Coba Lokal No. 2, Tengaran",
        "paket": "Paket 20 Mbps",
        "billing_mode": "pascabayar",
        "status_pembayaran": "BELUM_BAYAR",
        "total_tagihan": 150000,
        "periode_tagihan": "2026-12",
        "jatuh_tempo": date(2026, 12, 25),
        "is_overdue": False,
        "ip_router": "10.10.99.2",
        "mac_address": "AA:BB:CC:00:00:02",
        "nama_wifi": "WiFi-Coba-2",
        "speed": (18.2, 8.9, 15, 3),
        "rx_power": -18.20,
        "suhu_ont": 47.0,
        "status_koneksi": "NORMAL",
        "kuota_gb": 2088.1,
        "daily_gb": [280.4, 310.2, 295.0, 320.5, 290.0, 302.0, 290.0],
        "billing_cache": {
            "ok": True,
            "va_state": "active",
            "billing_mode": "pascabayar",
            "package_speed": "Paket 20 Mbps",
            "next_bill": {
                "id": "INV-COBA-002-202612",
                "number": "INV/2026/12/002",
                "billing_period": "2026-12",
                "due_date": "2026-12-25",
                "total": 150000,
                "overdue": False,
                "type": "bulanan",
            },
            "unpaid": [
                {
                    "id": "INV-COBA-002-202612",
                    "number": "INV/2026/12/002",
                    "billing_period": "2026-12",
                    "due_date": "2026-12-25",
                    "total": 150000,
                    "overdue": False,
                    "type": "bulanan",
                }
            ],
            "unpaid_total": 150000,
            "channels": [
                {
                    "channel": "BRI",
                    "bank": "BRI",
                    "va_number": "880108111111002",
                    "admin_fee": 2500,
                    "amount_to_pay": 152500,
                }
            ],
        },
        "ticket": {
            "id_tiket": "tkt202612010002",
            "kategori": "Koneksi Internet Lambat atau Terputus-putus",
            "deskripsi": "Uji coba laporan kendala dari akun Coba 2.",
            "status": "MENUNGGU",
            "catatan_teknisi": None,
        },
        "alert": {
            "tipe_alert": "TAGIHAN_REMINDER",
            "pesan": "Tagihan internet Desember 2026 sebesar Rp 150.000 belum dibayar (jatuh tempo 25 Des 2026).",
        },
    },
    {
        "id_pelanggan": "CUST-COBA-003",
        "nama": "Coba 3",
        "no_hp": "08111111003",
        "alamat": "Jl. Uji Coba Lokal No. 3, Tengaran",
        "paket": "Paket 20 Mbps",
        "billing_mode": "pascabayar",
        "status_pembayaran": "OVERDUE",
        "total_tagihan": 300000,
        "periode_tagihan": "2026-10",
        "jatuh_tempo": date(2026, 11, 25),
        "is_overdue": True,
        "ip_router": "10.10.99.3",
        "mac_address": "AA:BB:CC:00:00:03",
        "nama_wifi": "WiFi-Coba-3",
        "speed": (12.1, 5.4, 28, 7),
        "rx_power": -26.40,
        "suhu_ont": 52.0,
        "status_koneksi": "WARNING",
        "kuota_gb": 1250.6,
        "daily_gb": [150.2, 190.4, 175.0, 210.0, 165.0, 180.0, 180.0],
        "billing_cache": {
            "ok": True,
            "va_state": "active",
            "billing_mode": "pascabayar",
            "package_speed": "Paket 20 Mbps",
            "next_bill": {
                "id": "INV-COBA-003-202610",
                "number": "INV/2026/10/003",
                "billing_period": "2026-10",
                "due_date": "2026-11-25",
                "total": 150000,
                "overdue": True,
                "type": "bulanan",
            },
            "unpaid": [
                {
                    "id": "INV-COBA-003-202610",
                    "number": "INV/2026/10/003",
                    "billing_period": "2026-10",
                    "due_date": "2026-11-25",
                    "total": 150000,
                    "overdue": True,
                    "type": "bulanan",
                },
                {
                    "id": "INV-COBA-003-202611",
                    "number": "INV/2026/11/003",
                    "billing_period": "2026-11",
                    "due_date": "2026-12-25",
                    "total": 150000,
                    "overdue": False,
                    "type": "bulanan",
                },
            ],
            "unpaid_total": 300000,
            "channels": [
                {
                    "channel": "BRI",
                    "bank": "BRI",
                    "va_number": "880108111111003",
                    "admin_fee": 2500,
                    "amount_to_pay": 152500,
                }
            ],
        },
        "ticket": {
            "id_tiket": "tkt202612010003",
            "kategori": "Kendala Tagihan dan Pembayaran",
            "deskripsi": "Konfirmasi tunggakan 2 bulan akun Coba 3.",
            "status": "DIPROSES",
            "catatan_teknisi": "Sedang diverifikasi oleh admin cabang.",
        },
        "alert": {
            "tipe_alert": "TAGIHAN_REMINDER",
            "pesan": "Tagihan internet Oktober & November 2026 (Rp 300.000) telah melewati jatuh tempo. Mohon segera dilunasi.",
        },
    },
]


def main() -> None:
    now = get_now_wib()
    periode_bulan = now.strftime("%Y-%m")
    db = TenantDatabaseManager.get_tenant_session("tengaran")
    try:
        if not db.query(Paket).filter(Paket.nama == "Paket 20 Mbps").first():
            db.add(Paket(nama="Paket 20 Mbps", kecepatan_mbps=20, harga=150000, deskripsi="Paket Reguler 20 Mbps"))
            db.flush()

        for spec in COBA_ACCOUNTS:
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
            cust.is_monitored = False
            cust.status_lease = "bound"
            cust.status_isolir = False
            cust.status_verifikasi = "TERVERIFIKASI"
            cust.lokasi_gps = "-7.387220, 110.517022"
            cust.password_portal = spec["no_hp"]
            cust.password_hash = get_password_hash(spec["no_hp"])
            cust.billing_mode = spec["billing_mode"]
            cust.status_pembayaran = spec["status_pembayaran"]
            cust.total_tagihan = spec["total_tagihan"]
            cust.periode_tagihan = spec["periode_tagihan"]
            cust.jatuh_tempo = spec["jatuh_tempo"]
            cust.is_overdue = spec["is_overdue"]
            cust.billing_cache_json = json.dumps(spec["billing_cache"])
            cust.last_billing_sync = now
            dl, ul, ping, jitter = spec["speed"]
            cust.last_speed_download = dl
            cust.last_speed_upload = ul
            cust.last_speed_ping = ping
            cust.last_speed_jitter = jitter
            cust.last_speed_test_at = now
            db.flush()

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
            else:
                ont.ip_router = spec["ip_router"]
                ont.ip_ont = spec["ip_router"]
                ont.mac_address = spec["mac_address"]
                ont.nama_wifi = spec["nama_wifi"]
                ont.redaman_baseline = spec["rx_power"]

            db.query(LogPerformaONT).filter(LogPerformaONT.id_pelanggan == pid).delete()
            db.add(
                LogPerformaONT(
                    id_pelanggan=pid,
                    waktu_cek=now,
                    rx_power=spec["rx_power"],
                    suhu_ont=spec["suhu_ont"],
                    latency_ms=ping,
                    status_koneksi=spec["status_koneksi"],
                )
            )

            kuota = (
                db.query(KuotaPelanggan)
                .filter(KuotaPelanggan.id_pelanggan == pid, KuotaPelanggan.periode_bulan == periode_bulan)
                .first()
            )
            if not kuota:
                kuota = KuotaPelanggan(
                    id_pelanggan=pid,
                    periode_bulan=periode_bulan,
                    kuota_terpakai_gb=spec["kuota_gb"],
                )
                db.add(kuota)
            else:
                kuota.kuota_terpakai_gb = spec["kuota_gb"]

            db.query(LogKuotaHarian).filter(LogKuotaHarian.id_pelanggan == pid).delete()
            for idx, daily_val in enumerate(spec["daily_gb"]):
                d = (now - timedelta(days=6 - idx)).date()
                db.add(
                    LogKuotaHarian(
                        id_pelanggan=pid,
                        tanggal=d,
                        pemakaian_gb=daily_val,
                    )
                )

            if spec["ticket"]:
                t_spec = spec["ticket"]
                tkt = db.query(TiketKendala).filter(TiketKendala.id_tiket == t_spec["id_tiket"]).first()
                if not tkt:
                    db.add(
                        TiketKendala(
                            id_tiket=t_spec["id_tiket"],
                            id_pelanggan=pid,
                            kantor="tengaran",
                            kategori=t_spec["kategori"],
                            deskripsi=t_spec["deskripsi"],
                            no_wa_pelapor=spec["no_hp"],
                            redaman_saat_lapor=spec["rx_power"],
                            status_ont_saat_lapor=spec["status_koneksi"],
                            status=t_spec["status"],
                            catatan_teknisi=t_spec["catatan_teknisi"],
                            created_at=now,
                            updated_at=now,
                        )
                    )

            if spec["alert"]:
                db.query(AlertLog).filter(AlertLog.id_pelanggan == pid).delete()
                db.add(
                    AlertLog(
                        id_pelanggan=pid,
                        tipe_alert=spec["alert"]["tipe_alert"],
                        rx_power=spec["rx_power"],
                        pesan=spec["alert"]["pesan"],
                        target_recipients=spec["no_hp"],
                        status_kirim="SENT",
                        waktu_kirim=now,
                    )
                )

        db.commit()
        print("OK: 3 akun dummy (Coba 1, Coba 2, Coba 3) berhasil di-seed ke kantor tengaran.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
