#!/usr/bin/env python3
"""
Seeder idempoten 3 akun dummy lokal (Coba 1, Coba 2, Coba 3) di kantor tengaran:
1. Coba 1 (08111111001) -> LUNAS, 18 riwayat pembayaran, kuota kecil (42.5 GB)
2. Coba 2 (08111111002) -> BELUM_BAYAR (1 tagihan aktif + 6 riwayat), kuota besar (2088.1 GB -> 2.09 TB)
3. Coba 3 (08111111003) -> OVERDUE / Nunggak 3 bulan (Rp 450.000 + 4 riwayat), kuota besar (1250.6 GB -> 1.25 TB)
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


def _build_demo_channels(suffix: str, base_amount: int = 150000) -> list:
    return [
        {
            "channel": "800",
            "bank": "BRI Virtual Account",
            "bank_key": "bri",
            "va_number": f"8801081111110{suffix}",
            "admin_fee": 2500,
            "amount_to_pay": base_amount + 2500,
        },
        {
            "channel": "802",
            "bank": "Mandiri Virtual Account",
            "bank_key": "mandiri",
            "va_number": f"8902081111110{suffix}",
            "admin_fee": 4000,
            "amount_to_pay": base_amount + 4000,
        },
        {
            "channel": "702",
            "bank": "BCA Virtual Account",
            "bank_key": "bca",
            "va_number": f"7021081111110{suffix}",
            "admin_fee": 4000,
            "amount_to_pay": base_amount + 4000,
        },
    ]


def _build_demo_unpaid_invoice(inv_id: int, code_suffix: str, period: str, due_date: str, amount: int, overdue: bool) -> dict:
    year_str, month_str = period.split("-")
    return {
        "id": inv_id,
        "number": f"INV/{year_str}/{month_str}/{code_suffix}",
        "type": "langganan",
        "billing_period": period,
        "issue_date": f"{period}-01",
        "due_date": due_date,
        "subtotal": amount,
        "discount": 0,
        "total": amount,
        "status": "unpaid",
        "overdue": overdue,
        "items": [
            {
                "package_name": "Paket 20 Mbps",
                "package_speed": 20,
                "price": amount,
                "quantity": 1,
                "subtotal": amount,
            }
        ],
        "payment": None,
    }


def _build_demo_history(base_id: int, code_suffix: str, start_year: int, start_month: int, count: int, amount: int = 150000) -> list:
    methods = [
        ("gateway", "Virtual Account", "BRI Virtual Account"),
        ("gateway", "Virtual Account", "Mandiri Virtual Account"),
        ("transfer", "Transfer Bank", "BCA TeknoIndo"),
        ("tunai", "Tunai", None),
    ]
    rows = []
    year, month = start_year, start_month
    for idx in range(count):
        period = f"{year:04d}-{month:02d}"
        pay_day = 12 + (idx % 10)
        pay_date = f"{year:04d}-{month:02d}-{pay_day:02d}"
        method, method_label, bank_acc = methods[idx % len(methods)]
        inv_num = f"INV/{year:04d}/{month:02d}/{code_suffix}"
        inv_id = base_id - idx
        rows.append(
            {
                "id": inv_id,
                "date": pay_date,
                "amount": amount,
                "method": method,
                "method_label": method_label,
                "bank_account": bank_acc,
                "credit_used": 0,
                "credit_added": 0,
                "invoice": {
                    "id": inv_id,
                    "number": inv_num,
                    "type": "langganan",
                    "billing_period": period,
                    "total": amount,
                },
                "number": inv_num,
                "billing_period": period,
                "type": "langganan",
                "total": amount,
                "payment": {
                    "date": pay_date,
                    "amount": amount,
                    "method": method,
                    "method_label": method_label,
                },
            }
        )
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    return rows


_COBA2_UNPAID = [
    _build_demo_unpaid_invoice(900201, "002", "2026-12", "2026-12-25", 150000, False),
]

_COBA3_UNPAID = [
    _build_demo_unpaid_invoice(900301, "003", "2026-10", "2026-10-25", 150000, True),
    _build_demo_unpaid_invoice(900302, "003", "2026-11", "2026-11-25", 150000, True),
    _build_demo_unpaid_invoice(900303, "003", "2026-12", "2026-12-25", 150000, False),
]


COBA_ACCOUNTS = [
    {
        "id_pelanggan": "CUST-COBA-001",
        "nama": "Coba 1",
        "no_hp": "08111111001",
        "alamat": "Jl. Uji Coba Lokal No. 1, Tengaran",
        "paket": "Paket 20 Mbps",
        "billing_mode": "pascabayar",
        "status_pembayaran": "LUNAS",
        "status_isolir": False,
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
            "demo_static": True,
            "billing_page": {
                "ok": True,
                "va_state": "no_bill",
                "billing_mode": "pascabayar",
                "message": "Tagihan internet bulan ini sudah lunas. Terima kasih telah membayar tepat waktu.",
                "unpaid": [],
                "unpaid_count": 0,
                "unpaid_total": 0,
                "next_bill": None,
                "channels": [],
                "other_unpaid": [],
            },
            "history": {
                "invoices": _build_demo_history(800199, "001", 2026, 12, 18, 150000),
            },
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
        "status_isolir": False,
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
            "demo_static": True,
            "billing_page": {
                "ok": True,
                "va_state": "payable",
                "billing_mode": "pascabayar",
                "message": None,
                "unpaid": _COBA2_UNPAID,
                "unpaid_count": 1,
                "unpaid_total": 150000,
                "next_bill": {
                    "invoice_id": _COBA2_UNPAID[0]["id"],
                    "number": _COBA2_UNPAID[0]["number"],
                    "total": _COBA2_UNPAID[0]["total"],
                    "type": _COBA2_UNPAID[0]["type"],
                    "billing_period": _COBA2_UNPAID[0]["billing_period"],
                    "due_date": _COBA2_UNPAID[0]["due_date"],
                    "overdue": _COBA2_UNPAID[0]["overdue"],
                    "items": _COBA2_UNPAID[0]["items"],
                },
                "channels": _build_demo_channels("02", 150000),
                "other_unpaid": [],
            },
            "history": {
                "invoices": _build_demo_history(800299, "002", 2026, 11, 6, 150000),
            },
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
        "status_isolir": True,
        "total_tagihan": 450000,
        "periode_tagihan": "2026-10",
        "jatuh_tempo": date(2026, 10, 25),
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
            "demo_static": True,
            "billing_page": {
                "ok": True,
                "va_state": "payable",
                "billing_mode": "pascabayar",
                "message": None,
                "unpaid": _COBA3_UNPAID,
                "unpaid_count": 3,
                "unpaid_total": 450000,
                "next_bill": {
                    "invoice_id": _COBA3_UNPAID[0]["id"],
                    "number": _COBA3_UNPAID[0]["number"],
                    "total": _COBA3_UNPAID[0]["total"],
                    "type": _COBA3_UNPAID[0]["type"],
                    "billing_period": _COBA3_UNPAID[0]["billing_period"],
                    "due_date": _COBA3_UNPAID[0]["due_date"],
                    "overdue": _COBA3_UNPAID[0]["overdue"],
                    "items": _COBA3_UNPAID[0]["items"],
                },
                "channels": _build_demo_channels("03", 150000),
                "other_unpaid": _COBA3_UNPAID[1:],
            },
            "history": {
                "invoices": _build_demo_history(800399, "003", 2026, 9, 4, 150000),
            },
        },
        "ticket": {
            "id_tiket": "tkt202612010003",
            "kategori": "Kendala Tagihan dan Pembayaran",
            "deskripsi": "Konfirmasi tunggakan 3 bulan (Oktober, November, Desember 2026) akun Coba 3.",
            "status": "DIPROSES",
            "catatan_teknisi": "Sedang diverifikasi oleh admin cabang.",
        },
        "alert": {
            "tipe_alert": "TAGIHAN_REMINDER",
            "pesan": "Tagihan internet 3 bulan (Okt, Nov & Des 2026, total Rp 450.000) belum dilunasi. Mohon segera lakukan pembayaran.",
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
            cust.status_isolir = bool(spec.get("status_isolir", False))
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
                else:
                    tkt.kategori = t_spec["kategori"]
                    tkt.deskripsi = t_spec["deskripsi"]
                    tkt.status = t_spec["status"]
                    tkt.catatan_teknisi = t_spec["catatan_teknisi"]
                    tkt.updated_at = now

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
