from typing import Optional
from fastapi import APIRouter, Request, Depends, Body
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_portal_db
from app.portal.core.security import get_current_customer_optional, check_is_home_wifi
from app.portal.services.customer_service import PortalCustomerService

router = APIRouter(prefix="/wifi", tags=["Portal WiFi"])


@router.get("")
@router.get("/")
def portal_wifi_get(request: Request, db: Session = Depends(get_portal_db)):
    cust = get_current_customer_optional(request)
    if not cust:
        return JSONResponse(status_code=401, content={"authenticated": False})
        
    pelanggan, _ = PortalCustomerService.get_customer_by_id(cust.get("id_pelanggan"), db=db, hint_kantor=cust.get("kantor"))
    if not pelanggan:
        return JSONResponse(status_code=404, content={"ok": False, "message": "Data pelanggan tidak ditemukan!"})
        
    from app.core.security import get_trusted_client_ip
    client_ip = get_trusted_client_ip(request)
        
    ip_target = (pelanggan.ip_router or pelanggan.ip_ont or "").strip()
    
    is_home_wifi = check_is_home_wifi(request, pelanggan)

    perangkat = getattr(pelanggan, "perangkat", None)
    nama_wifi_db = (pelanggan.nama_wifi or (perangkat.nama_wifi if perangkat else None) or "").strip()
    pass_wifi_db = (pelanggan.password_wifi or (perangkat.password_wifi if perangkat else None) or "").strip()

    # Sinkronisasi on-demand SSID & Password WiFi dari modem jika di DB masih kosong
    if (not nama_wifi_db or not pass_wifi_db) and (ip_target or is_home_wifi):
        sync_ips = []
        if ip_target:
            sync_ips.append(ip_target)
        if is_home_wifi and "192.168.1.1" not in sync_ips:
            sync_ips.append("192.168.1.1")

        try:
            import requests
            from app.services.scraper.zte_scraper import ZTEScraper

            cred_candidates = []
            if getattr(pelanggan, "user_admin", None) and getattr(pelanggan, "pass_admin", None):
                cred_candidates.append((pelanggan.user_admin.strip(), pelanggan.pass_admin.strip()))
            for dc in PortalCustomerService.get_default_modem_credentials(db):
                if dc not in cred_candidates:
                    cred_candidates.append(dc)

            for m_ip in sync_ips:
                base_url = f"http://{m_ip}"
                sess = requests.Session()
                logged_in = False
                try:
                    for u_cand, p_cand in cred_candidates:
                        ok_login, r_login = ZTEScraper.attempt_login(sess, base_url, m_ip, u_cand, p_cand)
                        if ok_login:
                            logged_in = True
                            break
                        if r_login is None:
                            break
                    if not logged_in:
                        continue

                    dev_data = ZTEScraper.extract_device_and_wifi_data(sess, base_url, m_ip)
                    changed = False
                    if not nama_wifi_db and dev_data.get("nama_wifi"):
                        nama_wifi_db = dev_data["nama_wifi"]
                        pelanggan.nama_wifi = nama_wifi_db
                        if perangkat:
                            perangkat.nama_wifi = nama_wifi_db
                        changed = True
                    if not pass_wifi_db and dev_data.get("password_wifi"):
                        pass_wifi_db = dev_data["password_wifi"]
                        pelanggan.password_wifi = pass_wifi_db
                        if perangkat:
                            perangkat.password_wifi = pass_wifi_db
                        changed = True
                    if changed:
                        db.commit()
                        db.refresh(pelanggan)
                    break
                finally:
                    if logged_in:
                        ZTEScraper.logout(sess, base_url, m_ip)
        except Exception:
            pass

    default_ssid = f"WiFi-{pelanggan.nama.replace(' ', '')}" if pelanggan.nama else "WiFi-Rumah"
    current_ssid = nama_wifi_db or default_ssid
    current_password = pass_wifi_db or "Belum Disetel"
    
    return {
        "ok": True,
        "nama_wifi": current_ssid,
        "password_wifi": current_password,
        "is_connected_to_home_wifi": is_home_wifi,
        "client_ip": client_ip,
        "ip_router": ip_target
    }


@router.post("/ganti")
def portal_wifi_change(
    request: Request,
    body: Optional[dict] = Body(default=None),
    db: Session = Depends(get_portal_db)
):
    cust = get_current_customer_optional(request)
    if not cust:
        return JSONResponse(status_code=401, content={"authenticated": False})
        
    body = body or {}
    nama_wifi = str(body.get("nama_wifi") or "").strip()
    password_wifi = body.get("password_wifi", "").strip()
    konfirmasi = body.get("konfirmasi_password", "").strip()
    
    if len(nama_wifi) < 3:
        return JSONResponse(status_code=400, content={"ok": False, "message": "Nama WiFi (SSID) minimal 3 karakter!"})
        
    if len(password_wifi) < 8:
        return JSONResponse(status_code=400, content={"ok": False, "message": "Kata sandi WiFi minimal 8 karakter!"})
        
    if password_wifi != konfirmasi:
        return JSONResponse(status_code=400, content={"ok": False, "message": "Konfirmasi kata sandi tidak cocok!"})
        
    pelanggan, _ = PortalCustomerService.get_customer_by_id(cust.get("id_pelanggan"), db=db, hint_kantor=cust.get("kantor"))
    if not pelanggan:
        return JSONResponse(status_code=404, content={"ok": False, "message": "Data pelanggan tidak ditemukan!"})
        
    ip_target = (pelanggan.ip_router or pelanggan.ip_ont or "").strip()
    
    is_home_wifi = check_is_home_wifi(request, pelanggan)
            
    if not is_home_wifi:
        return JSONResponse(
            status_code=403,
            content={
                "ok": False,
                "is_connected_to_home_wifi": False,
                "message": "Gagal: Anda tidak terhubung ke WiFi rumah ini! Sambungkan HP/laptop Anda ke sinyal WiFi rumah terlebih dahulu untuk mengubah pengaturan."
            }
        )
        
    from app.services.ont_scraper_service import ONTScraperService
    
    target_modem_ips = []
    if ip_target:
        target_modem_ips.append(ip_target)
    if "192.168.1.1" not in target_modem_ips:
        target_modem_ips.append("192.168.1.1")

    user_ont = pelanggan.user_admin or "admin"
    pass_ont = pelanggan.pass_admin or "admin"
    
    modem_updated = False
    modem_error_msg = ""

    default_creds_tuples = PortalCustomerService.get_default_modem_credentials(db)

    for m_ip in target_modem_ips:
        try:
            update_res = ONTScraperService.update_wifi_credentials(
                ip=m_ip,
                user_admin=user_ont,
                pass_admin=pass_ont,
                new_ssid=nama_wifi,
                new_wifi_password=password_wifi,
                default_credentials=default_creds_tuples,
                dry_run=False
            )
            if update_res.get("success"):
                modem_updated = True
                break
            else:
                modem_error_msg = update_res.get("message", "")
        except Exception as ex:
            modem_error_msg = str(ex)

    old_ssid = (pelanggan.nama_wifi or "").strip()
    old_pass = (pelanggan.password_wifi or "").strip()

    pelanggan.nama_wifi = nama_wifi
    pelanggan.password_wifi = password_wifi
    if hasattr(pelanggan, "perangkat") and pelanggan.perangkat:
        pelanggan.perangkat.nama_wifi = nama_wifi
        pelanggan.perangkat.password_wifi = password_wifi

    db.commit()
    db.refresh(pelanggan)

    # Deteksi spesifik perubahan SSID vs Kata Sandi WiFi
    ssid_changed = (nama_wifi != old_ssid)
    pass_changed = (password_wifi != old_pass)

    if ssid_changed and pass_changed:
        aksi = "UBAH_WIFI"
        keterangan = f"Pelanggan mengubah SSID ('{old_ssid or '-'}' -> '{nama_wifi}') dan kata sandi WiFi ({'Sukses ke ONT' if modem_updated else 'Tersimpan lokal di DB'})"
    elif ssid_changed:
        aksi = "UBAH_SSID_WIFI"
        keterangan = f"Pelanggan mengubah nama WiFi (SSID): '{old_ssid or '-'}' -> '{nama_wifi}' ({'Sukses ke ONT' if modem_updated else 'Tersimpan lokal di DB'})"
    elif pass_changed:
        aksi = "UBAH_SANDI_WIFI"
        keterangan = f"Pelanggan memperbarui kata sandi WiFi untuk SSID '{nama_wifi}' ({'Sukses ke ONT' if modem_updated else 'Tersimpan lokal di DB'})"
    else:
        aksi = "UBAH_WIFI"
        keterangan = f"Pelanggan menyimpan pengaturan WiFi '{nama_wifi}'"

    from app.portal.services.customer_activity_service import CustomerActivityService
    CustomerActivityService.record(
        db=db,
        id_pelanggan=pelanggan.id_pelanggan,
        aksi=aksi,
        kategori="WIFI",
        keterangan=keterangan,
        request=request
    )

    pesan_sukses = "Nama WiFi (SSID) dan Kata Sandi baru berhasil diperbarui langsung ke modem router dan database!"
    if not modem_updated and modem_error_msg:
        pesan_sukses = f"Tersimpan di database. Catatan modem: {modem_error_msg}"

    return {
        "ok": True,
        "modem_updated": modem_updated,
        "message": pesan_sukses,
        "nama_wifi": nama_wifi,
        "password_wifi": password_wifi
    }


@router.get("/perangkat-terhubung")
def portal_get_connected_devices(request: Request, db: Session = Depends(get_portal_db)):
    """
    Mendapatkan riwayat perangkat terhubung milik pelanggan yang sedang login di TeknoCust.
    """
    cust = get_current_customer_optional(request)
    if not cust:
        return JSONResponse(status_code=401, content={"ok": False, "message": "Belum login"})
    
    id_pel = cust.get("id_pelanggan")
    pel, target_db = PortalCustomerService.get_customer_by_id(id_pel, db=db, hint_kantor=cust.get("kantor"))
    if not target_db:
        target_db = db

    from app.services.connected_device_service import ConnectedDeviceService
    try:
        devices = ConnectedDeviceService.get_connected_devices(db=target_db, id_pelanggan=id_pel)
    finally:
        if target_db is not db:
            try:
                target_db.close()
            except Exception:
                pass

    return {
        "ok": True,
        "id_pelanggan": id_pel,
        "total": len(devices),
        "devices": devices
    }


@router.post("/perangkat-terhubung/scan")
def portal_scan_connected_devices(request: Request, db: Session = Depends(get_portal_db)):
    """
    Live scanning mandiri perangkat terhubung langsung ke modem ONT dari aplikasi TeknoCust.
    """
    cust = get_current_customer_optional(request)
    if not cust:
        return JSONResponse(status_code=401, content={"ok": False, "message": "Belum login"})
    
    id_pel = cust.get("id_pelanggan")
    pel, target_db = PortalCustomerService.get_customer_by_id(id_pel, db=db, hint_kantor=cust.get("kantor"))
    if not target_db:
        target_db = db

    from app.services.connected_device_service import ConnectedDeviceService
    try:
        res = ConnectedDeviceService.scan_and_sync_ont_devices(db=target_db, id_pelanggan=id_pel)
    finally:
        if target_db is not db:
            try:
                target_db.close()
            except Exception:
                pass

    return {
        "ok": res.get("success", False),
        "message": res.get("message", ""),
        "total": res.get("total", 0),
        "devices": res.get("devices", [])
    }


@router.post("/perangkat-terhubung/toggle-block")
def portal_toggle_block_device(
    request: Request,
    body: Optional[dict] = Body(default=None),
    db: Session = Depends(get_portal_db)
):
    """
    Blokir atau Buka Blokir (Unblock) perangkat WiFi/LAN yang terhubung ke modem.
    """
    cust = get_current_customer_optional(request)
    if not cust:
        return JSONResponse(status_code=401, content={"ok": False, "message": "Belum login"})

    id_pel = cust.get("id_pelanggan")
    body = body or {}
    mac = str(body.get("mac_address") or "").strip()
    block = body.get("block", None)

    if not mac:
        return JSONResponse(status_code=400, content={"ok": False, "message": "MAC Address perangkat wajib disertakan."})

    pel, target_db = PortalCustomerService.get_customer_by_id(id_pel, db=db, hint_kantor=cust.get("kantor"))
    if not target_db:
        target_db = db

    from app.services.connected_device_service import ConnectedDeviceService
    try:
        res = ConnectedDeviceService.toggle_block_device(db=target_db, id_pelanggan=id_pel, mac_address=mac, block=block)
        if res.get("success"):
            is_blk = res.get("is_blocked", False)
            dev_name = (res.get("device") or {}).get("hostname") or mac
            from app.portal.services.customer_activity_service import CustomerActivityService
            CustomerActivityService.record(
                db=target_db,
                id_pelanggan=id_pel,
                aksi="BLOKIR_MAC" if is_blk else "UNBLOK_MAC",
                kategori="KEAMANAN",
                keterangan=f"Pelanggan {'memblokir' if is_blk else 'membuka blokir'} perangkat WiFi '{dev_name}' ({mac})",
                request=request
            )
    finally:
        if target_db is not db:
            try:
                target_db.close()
            except Exception:
                pass

    return {
        "ok": res.get("success", False),
        "message": res.get("message", ""),
        "is_blocked": res.get("is_blocked"),
        "device": res.get("device")
    }
