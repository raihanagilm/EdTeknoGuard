"""
zte_scraper.py - Modul Khusus Scraper & Konfigurasi ONT ZTE GM220-S & F6xx
Menangani login berbasis SHA-256 salted/Unicom CU, ekstraksi WiFi SSID/Key,
daftar perangkat terhubung (associated/DHCP), update WiFi, dan MAC Filtering fisik.
"""

import re
import html
import time
import random
import hashlib
import logging
import subprocess
from typing import Dict, Any, Optional, Tuple, List
import requests

logger = logging.getLogger("zte_scraper")

STATUS_DEV_PATH = "/getpage.gch?pid=1002&nextpage=status_dev_info_t.gch"
WLAN_ESSID_PATH = "/getpage.gch?pid=1002&nextpage=net_wlan_essid_t.gch"
WLAN_SECURITY_PATH = "/getpage.gch?pid=1002&nextpage=net_wlan_secrity_t.gch"
WLAN_ASSOCIATED_PATHS = [
    "/getpage.gch?pid=1002&nextpage=net_dhcp_dynamic_t.gch",
    "/getpage.gch?pid=1002&nextpage=net_wlan_assoc_t.gch",
    "/getpage.gch?pid=1002&nextpage=dhcp_client_list_t.gch",
    "/getpage.gch?pid=1002&nextpage=net_wlan_user_t.gch",
    "/getpage.gch?pid=1002&nextpage=e8_status_wlan_info_t.gch",
    "/getpage.gch?pid=1002&nextpage=status_wlan_info_t.gch"
]

class ZTEScraper:

    @staticmethod
    def decode_hex_string(val: Optional[str]) -> Optional[str]:
        """Mendekode karakter hex escape ZTE seperti \\x20 (spasi), \\x2d (-), \\x2e (.), dll."""
        if not val:
            return val
        def replace_hex(m):
            try:
                return chr(int(m.group(1), 16))
            except Exception:
                return m.group(0)
        return re.sub(r'\\x([0-9a-fA-F]{2})', replace_hex, str(val)).strip()

    @staticmethod
    def get_login_token(session: requests.Session, base_url: str) -> str:
        """Mengekstrak Frm_Logintoken dinamis yang diatur oleh fungsi dosubmit() di javascript."""
        try:
            r = session.get(f"{base_url}/", timeout=6, headers={"Connection": "close"})
            m = re.search(r'Frm_Logintoken.*?\.value\s*=\s*["\'](\w+)["\']', r.text)
            return m.group(1) if m else "5"
        except Exception:
            return "5"

    @classmethod
    def attempt_login(
        cls,
        session: requests.Session,
        base_url: str,
        host: str,
        user: str,
        password: str,
        probe_text: Optional[str] = None
    ) -> Tuple[bool, Optional[requests.Response]]:
        """
        Mencoba login ke Web GUI modem ONT secara adaptif universal (Heuristic Engine).
        Secara dinamis mendeteksi form, field user, field password, token tersembunyi,
        serta mekanisme enkripsi/hashing (SHA-256 salted, MD5, atau Plaintext).
        """
        login_html = probe_text
        if not login_html:
            try:
                r_init = session.get(f"{base_url}/", timeout=4, headers={"Connection": "close"})
                login_html = r_init.text
            except Exception:
                return False, None

        # 1. Ekstraksi tag hidden input
        hidden_inputs: Dict[str, str] = {}
        for m in re.finditer(r'<input[^>]+type=["\']hidden["\'][^>]*>', login_html, re.I):
            tag = m.group(0)
            m_name = re.search(r'name=["\']([^"\']+)["\']', tag, re.I)
            m_val = re.search(r'value=["\']([^"\']*)["\']', tag, re.I)
            if m_name:
                hidden_inputs[m_name.group(1)] = m_val.group(1) if m_val else ""

        # 2. Ekstraksi Frm_Logintoken
        m_tok = re.search(r'Frm_Logintoken.*?\.value\s*=\s*["\'](\w+)["\']', login_html)
        token = m_tok.group(1) if m_tok else hidden_inputs.get("Frm_Logintoken", "5")
        hidden_inputs["Frm_Logintoken"] = token

        # 3. Deteksi form action target
        form_action = ""
        m_form = re.search(r'<form[^>]+action=["\']([^"\']*)["\']', login_html, re.I)
        if m_form:
            form_action = m_form.group(1).strip()
        if form_action and not form_action.startswith("http") and not form_action.startswith("/"):
            post_url = f"{base_url}/{form_action}"
        elif form_action and form_action.startswith("/"):
            post_url = f"{base_url}{form_action}"
        else:
            post_url = f"{base_url}/"

        # 4. Deteksi mekanisme enkripsi/hash
        is_sha256 = ("passwordSHA256" in login_html or "UserRandomNum" in login_html or "sha256" in login_html.lower())
        is_md5 = ("calc_md5" in login_html or "hex_md5" in login_html or "md5.js" in login_html.lower())
        setattr(session, "is_sha256", is_sha256)

        # 5. Siapkan payload
        payload = dict(hidden_inputs)
        payload["action"] = payload.get("action", "login")
        payload["Right"] = payload.get("Right", "")
        payload["frashnum"] = payload.get("frashnum", "")

        if is_sha256:
            random_num = str(random.randint(10000000, 99999999))
            hashed_pwd = hashlib.sha256((password + random_num).encode("utf-8")).hexdigest()
            payload["UserRandomNum"] = random_num
            final_pwd = hashed_pwd
        elif is_md5:
            final_pwd = hashlib.md5(password.encode("utf-8")).hexdigest()
        else:
            final_pwd = password

        # Deteksi Unicom / F477V2
        is_unicom_cu = ("_cu_url" in login_html or "welcome-imgadm" in login_html or "menu_cu.css" in login_html or "admShow" in login_html)
        if is_unicom_cu:
            payload["_cu_url"] = "1"
            if "user" in user.lower() and "admin" not in user.lower():
                payload["Right"] = "2"
            else:
                payload["Right"] = "1"
            setattr(session, "is_unicom_cu", True)

        m_user_field = re.search(r'<input[^>]+name=["\']((?:user|user_?name|txtUser|account|loginname))["\']', login_html, re.I)
        user_field_name = m_user_field.group(1) if m_user_field else "username"

        m_pass_field = re.search(r'<input[^>]+type=["\']password["\'][^>]+name=["\']([^"\']+)["\']', login_html, re.I)
        pass_field_name = m_pass_field.group(1) if m_pass_field else "Password"

        payload[user_field_name] = user
        payload["Username"] = user
        payload["username"] = user
        payload[pass_field_name] = final_pwd
        payload["Password"] = final_pwd
        payload["password"] = final_pwd

        headers = {
            "Host": host,
            "Referer": f"{base_url}/",
            "Origin": base_url,
            "Connection": "keep-alive",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }

        try:
            r = session.post(post_url, data=payload, headers=headers, timeout=10, allow_redirects=True)
        except Exception:
            return False, None

        text_lower = r.text.lower()
        is_failed = (
            "user information is error" in text_lower or
            "wrong username or password" in text_lower or
            "wrong username" in text_lower or
            "wrong password" in text_lower or
            "password error" in text_lower or
            "setdisabled()" in r.text or
            "setdisable()" in r.text.lower() or
            "three consecutive login failures" in text_lower or
            "login_token_error" in text_lower or
            "login failed" in text_lower or
            "invalid password" in text_lower or
            "authentication failed" in text_lower or
            "incorrect username" in text_lower
        )

        is_success = (
            not is_failed and (
                "template.gch" in r.text or
                "top.gch" in r.text or
                "start.ghtml" in r.text or
                "status_dev_info_t.gch" in r.text or
                "pon_status_link_info_t.gch" in r.text or
                "start.ghtml" in r.url or
                "template.gch" in r.url or
                "main.html" in r.text or
                "index.html" in r.url or
                "home.asp" in r.url or
                "status_pon.asp" in r.text or
                "menu_cu.css" in r.text or
                "unicom.html" in r.text or
                "unicom.html" in r.url or
                (r.status_code == 200 and len(r.text) > 300 and 'type="password"' not in r.text and "Frm_Logintoken" not in r.text)
            )
        )

        return is_success, r

    @staticmethod
    def get_mac_from_arp(ip: str) -> Optional[str]:
        """Membaca cache ARP OS untuk IP tertentu sebagai auto-deteksi MAC."""
        try:
            out = subprocess.check_output(["arp", "-a", ip], text=True, timeout=1.5, stderr=subprocess.DEVNULL)
            m = re.search(r'([0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}[:-][0-9a-fA-F]{2})', out)
            if m:
                return m.group(1).replace("-", ":").upper()
        except Exception:
            pass
        return None

    @classmethod
    def extract_device_and_wifi_data(cls, session: requests.Session, base_url: str, host: str) -> Dict[str, Optional[str]]:
        """Mengekstrak MAC Address, SSID WiFi, dan Password WiFi dari Web GUI ONT."""
        headers = {
            "Host": host,
            "Referer": f"{base_url}/template.gch",
            "Connection": "keep-alive",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        res = {"mac_address": None, "nama_wifi": None, "password_wifi": None, "jenis_modem": None}
        dev_content = ""

        # 1. MAC Address & Model Modem dari Status Device Info
        try:
            r_dev = session.get(f"{base_url}{STATUS_DEV_PATH}", headers=headers, timeout=8)
            if r_dev.status_code == 200:
                dev_content = html.unescape(r_dev.text)
                content = dev_content

                m_mac_cell = re.search(r'>\s*MAC\s*</td>\s*<td[^>]*>(.*?)</td>', content, re.I | re.S)
                if m_mac_cell:
                    raw_cell = html.unescape(m_mac_cell.group(1))
                    clean_mac = re.sub(r'<[^>]+>', '', raw_cell).strip().replace("-", ":").upper()
                    m_found = re.search(r'([0-9A-F]{2}(?::[0-9A-F]{2}){5})', clean_mac)
                    if m_found:
                        res["mac_address"] = m_found.group(1)

                if not res["mac_address"]:
                    m_mac = re.search(r'id=["\'](?:Frm_MACAddress|Frm_PonMac|Frm_EthMac)["\'][^>]*>(.*?)</td>', content, re.I)
                    if m_mac:
                        raw_cell = html.unescape(m_mac.group(1))
                        clean_mac = re.sub(r'<[^>]+>', '', raw_cell).strip().replace("-", ":").upper()
                        m_found = re.search(r'([0-9A-F]{2}(?::[0-9A-F]{2}){5})', clean_mac)
                        if m_found:
                            res["mac_address"] = m_found.group(1)

                m_model = re.search(r'id=["\'](?:Frm_ModelName|Frm_ProductName|Frm_DeviceType|Frm_DevType|model_name)["\'][^>]*>(.*?)</td>', content, re.I | re.S)
                if not m_model:
                    m_model = re.search(r'>\s*(?:Model\s*(?:Name)?|Product\s*Name|Device\s*Type|Tipe\s*Perangkat)\s*</td>\s*<td[^>]*>(.*?)</td>', content, re.I | re.S)
                if m_model:
                    raw_model = html.unescape(m_model.group(1))
                    clean_model = re.sub(r'<[^>]+>', '', raw_model).strip()
                    if clean_model and len(clean_model) <= 40:
                        res["jenis_modem"] = clean_model
        except Exception:
            pass

        if not res["mac_address"]:
            res["mac_address"] = cls.get_mac_from_arp(host)

        is_f663_family = any(
            marker in f"{res.get('jenis_modem') or ''} {dev_content}".lower()
            for marker in ("f663", "f670")
        )

        # 2. SSID dari e8_status_wlan_info_t.gch
        if not res["nama_wifi"]:
            try:
                r_wlan_info = session.get(f"{base_url}/getpage.gch?pid=1002&nextpage=e8_status_wlan_info_t.gch", headers=headers, timeout=8)
                if r_wlan_info.status_code == 200 and "logout_from" not in r_wlan_info.text and "Frm_Logintoken" not in r_wlan_info.text:
                    txt_wlan_info = r_wlan_info.text
                    m_essid0 = re.search(r"Transfer_meaning\s*\(\s*['\"]ESSID0['\"]\s*,\s*['\"]([^'\"]+)['\"]\s*\)", txt_wlan_info)
                    if m_essid0:
                        decoded_val = cls.decode_hex_string(m_essid0.group(1))
                        if decoded_val:
                            decoded_val = html.unescape(decoded_val)
                            if decoded_val.strip():
                                res["nama_wifi"] = decoded_val.strip()
            except Exception as e:
                logger.debug(f"Gagal membaca e8_status_wlan_info dari {host}: {e}")

        # 3. Khusus ZTE F663/F670: baca pon_net_wlan_conf1_t.gch lebih dulu sebelum endpoint GM220-S
        if is_f663_family and (not res["nama_wifi"] or not res["password_wifi"]):
            cls._extract_pon_wlan_conf1(session, base_url, headers, host, res)

        # 4. SSID & Password jalur GM220-S (net_wlan_essid_t & net_wlan_secrity_t)
        if not is_f663_family and not res["nama_wifi"]:
            try:
                r_essid = session.get(f"{base_url}{WLAN_ESSID_PATH}", headers=headers, timeout=8)
                if r_essid.status_code == 200 and "logout_from" not in r_essid.text and "Frm_Logintoken" not in r_essid.text:
                    txt_essid = html.unescape(r_essid.text)
                    m_tm_essid = re.findall(r"Transfer_meaning\s*\(\s*['\"]ESSID['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*\)", txt_essid)
                    non_empty_essid = [x.strip() for x in m_tm_essid if x.strip()]
                    if non_empty_essid:
                        res["nama_wifi"] = non_empty_essid[-1]
                    if not res["nama_wifi"]:
                        m_var = re.search(r'var\s+ESSID\s*=\s*["\']([^"\']+)["\']', txt_essid, re.I)
                        if m_var and m_var.group(1).strip():
                            res["nama_wifi"] = m_var.group(1).strip()
            except Exception as e:
                logger.debug(f"Gagal membaca WLAN ESSID dari {host}: {e}")

        if not is_f663_family and not res["password_wifi"]:
            try:
                r_sec = session.get(f"{base_url}{WLAN_SECURITY_PATH}", headers=headers, timeout=8)
                if r_sec.status_code == 200 and "logout_from" not in r_sec.text and "Frm_Logintoken" not in r_sec.text:
                    txt_sec = html.unescape(r_sec.text)
                    m_tm_pass = re.findall(r"Transfer_meaning\s*\(\s*['\"](?:KeyPassphrase|PreSharedKey)['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*\)", txt_sec)
                    non_empty_pass = [x.strip() for x in m_tm_pass if x.strip()]
                    if non_empty_pass:
                        res["password_wifi"] = non_empty_pass[-1]
                    if not res["nama_wifi"]:
                        m_tm_essid2 = re.findall(r"Transfer_meaning\s*\(\s*['\"]ESSID['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*\)", txt_sec)
                        non_empty_essid2 = [x.strip() for x in m_tm_essid2 if x.strip()]
                        if non_empty_essid2:
                            res["nama_wifi"] = non_empty_essid2[-1]
                    if not res["password_wifi"]:
                        m_wpa_inp = re.search(r'id=["\'](?:Frm_KeyPassphrase|Frm_Passphrase)["\'][^>]*value=["\']([^"\']+)["\']', txt_sec, re.I)
                        if m_wpa_inp and m_wpa_inp.group(1).strip():
                            res["password_wifi"] = m_wpa_inp.group(1).strip()
            except Exception as e:
                logger.debug(f"Gagal membaca WLAN Security dari {host}: {e}")

        # 5. Fallback SSID & Password dari pon_net_wlan_conf1_t.gch jika jenis modem belum terdeteksi
        if not res["nama_wifi"] or not res["password_wifi"]:
            cls._extract_pon_wlan_conf1(session, base_url, headers, host, res)

        if res["nama_wifi"]:
            res["nama_wifi"] = html.unescape(cls.decode_hex_string(res["nama_wifi"]) or "").strip() or res["nama_wifi"]
        if res["password_wifi"]:
            res["password_wifi"] = html.unescape(cls.decode_hex_string(res["password_wifi"]) or "").strip() or res["password_wifi"]

        # Fallback Heuristik Model
        if not res["jenis_modem"]:
            combined_probe = (dev_content + " " + getattr(session, "probe_html", "")).lower()
            if "gm220-s" in combined_probe or "gm220" in combined_probe:
                res["jenis_modem"] = "GM220-S"
            elif "f663" in combined_probe:
                res["jenis_modem"] = "ZTE F663"
            elif "f609" in combined_probe:
                res["jenis_modem"] = "ZTE F609"
            elif "f670" in combined_probe:
                res["jenis_modem"] = "ZTE F670L"
            elif "zte" in combined_probe or "zte.com" in combined_probe or "template.gch" in combined_probe:
                res["jenis_modem"] = "ZTE XPON"

        return res

    @classmethod
    def _parse_transfer_meaning(cls, html_txt: str) -> Dict[str, str]:
        """Mengekstrak pasangan kunci-nilai Transfer_meaning terakhir yang tidak kosong."""
        decoded_txt = html.unescape(html_txt)
        parsed: Dict[str, str] = {}
        for k, v in re.findall(
            r"Transfer_meaning\s*\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*\)",
            decoded_txt,
        ):
            clean_v = html.unescape(cls.decode_hex_string(v) or "").strip()
            if clean_v or k not in parsed:
                parsed[k] = clean_v
        return parsed

    @classmethod
    def _extract_pon_wlan_conf1(
        cls,
        session: requests.Session,
        base_url: str,
        headers: Dict[str, str],
        host: str,
        res: Dict[str, Optional[str]],
    ) -> None:
        """Membaca ESSID & KeyPassphrase WLAN utama pada ZTE F663/F670."""
        try:
            r_f663 = session.get(
                f"{base_url}/getpage.gch?pid=1002&nextpage=pon_net_wlan_conf1_t.gch",
                headers=headers,
                timeout=8,
            )
            if (
                r_f663.status_code == 200
                and "logout_from" not in r_f663.text
                and "Frm_Logintoken" not in r_f663.text
            ):
                tm = cls._parse_transfer_meaning(r_f663.text)
                if not res["nama_wifi"] and tm.get("ESSID"):
                    res["nama_wifi"] = tm["ESSID"]
                if not res["password_wifi"]:
                    pass_val = tm.get("KeyPassphrase") or tm.get("PreSharedKey")
                    if pass_val:
                        res["password_wifi"] = pass_val
        except Exception as e:
            logger.debug(f"Gagal membaca pon_net_wlan_conf1 dari {host}: {e}")

    @classmethod
    def scrape_connected_devices(cls, session: requests.Session, base_url: str, host: str) -> List[Dict[str, Any]]:
        """Mengekstrak daftar perangkat yang sedang terhubung ke modem ONT (WiFi / LAN)."""
        headers = {
            "Host": host,
            "Referer": f"{base_url}/template.gch",
            "Connection": "keep-alive",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        devices = []
        seen_macs = set()

        for path in WLAN_ASSOCIATED_PATHS:
            try:
                r = session.get(f"{base_url}{path}", headers=headers, timeout=6)
                if r.status_code != 200 or "logout_from" in r.text or len(r.text) < 100:
                    continue

                html_text = html.unescape(r.text)

                tr_matches = re.findall(r'<tr[^>]*>(.*?)</tr>', html_text, re.I | re.S)
                for tr in tr_matches:
                    mac_found = re.search(r'([0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5})', tr)
                    if mac_found:
                        mac_clean = mac_found.group(1).replace("-", ":").upper()
                        if mac_clean in seen_macs:
                            continue

                        ip_found = re.search(r'\b(192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+)\b', tr)
                        ip_str = ip_found.group(1) if ip_found else None

                        tds = re.findall(r'<td[^>]*>(.*?)</td>', tr, re.I | re.S)
                        hostname = None
                        rssi = None
                        for td in tds:
                            clean_td = re.sub(r'<[^>]+>', '', td).strip()
                            if not clean_td or clean_td == mac_clean or (ip_str and clean_td == ip_str):
                                continue
                            m_rssi = re.search(r'([+-]?\d+)\s*(?:dBm|%|db)?', clean_td, re.I)
                            if m_rssi and ("dbm" in clean_td.lower() or abs(int(m_rssi.group(1))) > 20):
                                try:
                                    rssi = int(m_rssi.group(1))
                                    continue
                                except Exception:
                                    pass
                            if not hostname and len(clean_td) >= 2 and not clean_td.isdigit():
                                hostname = clean_td[:60]

                        seen_macs.add(mac_clean)
                        devices.append({
                            "mac_address": mac_clean,
                            "ip_address": ip_str,
                            "hostname": hostname,
                            "tipe_koneksi": "WIFI" if "wlan" in path.lower() else "LAN",
                            "rssi": rssi,
                            "status": "ONLINE"
                        })

                zte_calls = re.findall(r"Transfer_meaning\s*\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*\)", html_text)
                if zte_calls:
                    zte_items = {}
                    for k, v in zte_calls:
                        decoded_v = re.sub(r'\\x([0-9a-fA-F]{2})', lambda m: chr(int(m.group(1), 16)), v).strip()
                        m_idx = re.match(r'([A-Za-z]+)(\d+)', k)
                        if m_idx:
                            field_name, item_idx = m_idx.group(1), int(m_idx.group(2))
                            zte_items.setdefault(item_idx, {})[field_name] = decoded_v

                    for _, item_data in sorted(zte_items.items()):
                        mac_raw = item_data.get("MACAddr") or item_data.get("MacAddr")
                        if not mac_raw:
                            continue
                        m_mac = re.search(r'([0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5})', mac_raw)
                        if not m_mac:
                            continue
                        clean_mac = m_mac.group(1).replace("-", ":").upper()
                        if clean_mac in seen_macs or clean_mac == "00:00:00:00:00:00" or clean_mac == "FF:FF:FF:FF:FF:FF":
                            continue

                        ip_val = item_data.get("IPAddr") or item_data.get("IpAddr")
                        host_val = item_data.get("HostName") or item_data.get("Hostname")
                        phy_port = item_data.get("PhyPortName") or ""
                        is_wifi = "SSID" in phy_port.upper() or "WLAN" in path.lower() or "WIFI" in phy_port.upper()

                        seen_macs.add(clean_mac)
                        devices.append({
                            "mac_address": clean_mac,
                            "ip_address": ip_val if ip_val and ip_val != "0.0.0.0" else None,
                            "hostname": host_val if host_val else None,
                            "tipe_koneksi": "WIFI" if is_wifi else "LAN",
                            "rssi": None,
                            "status": "ONLINE"
                        })
            except Exception as e:
                logger.debug(f"Pengecekan associated devices di {path} untuk {host} gagal: {e}")
                continue

        return devices

    @classmethod
    def _build_candidates(
        cls,
        user_admin: str,
        pass_admin: str,
        default_credentials: Optional[List[Tuple[str, str]]] = None,
    ) -> List[Tuple[str, str]]:
        """Menyusun daftar kredensial unik (kredensial pelanggan lebih dulu)."""
        candidates: List[Tuple[str, str]] = []
        if user_admin and pass_admin:
            candidates.append((user_admin.strip(), pass_admin.strip()))
        if default_credentials:
            for item in default_credentials:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    c_pair = (item[0].strip(), item[1].strip())
                    if c_pair not in candidates:
                        candidates.append(c_pair)
        return candidates

    @classmethod
    def _login_with_candidates(
        cls,
        session: requests.Session,
        base_url: str,
        host: str,
        candidates: List[Tuple[str, str]],
    ) -> Tuple[bool, bool]:
        """Mencoba login berurutan; berhenti seketika jika IP ONT tidak terjangkau."""
        for cand_user, cand_pass in candidates:
            ok, r_login = cls.attempt_login(session, base_url, host, cand_user, cand_pass)
            if ok:
                return True, False
            if r_login is None:
                return False, True
        return False, False

    @classmethod
    def update_wifi_credentials(
        cls,
        ip: str,
        user_admin: str,
        pass_admin: str,
        new_ssid: Optional[str] = None,
        new_wifi_password: Optional[str] = None,
        default_credentials: Optional[List[Tuple[str, str]]] = None,
        dry_run: bool = True
    ) -> Dict[str, Any]:
        """Mengubah SSID & Password WiFi modem ONT ZTE (F663NV3A & GM220-S) via Web GUI."""
        host = ip.strip()
        base_url = f"http://{host}"

        if dry_run:
            logger.info(f"[DRY-RUN] Permintaan ganti WiFi ONT {host} -> SSID: '{new_ssid}', Pass: '{new_wifi_password}' (Disimpan di DB, eksekusi fisik dilewati).")
            return {
                "success": True,
                "mode": "DRY_RUN",
                "message": "Mode aman aktif (dry_run=True): Perubahan WiFi berhasil divalidasi dan dicatat tanpa modifikasi perangkat fisik.",
                "ip": host,
                "nama_wifi": new_ssid,
                "password_wifi": new_wifi_password
            }

        session = requests.Session()
        headers = {
            "Host": host,
            "Referer": f"{base_url}/template.gch",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }

        candidates = cls._build_candidates(user_admin, pass_admin, default_credentials)
        ok, unreachable = cls._login_with_candidates(session, base_url, host, candidates)
        if not ok:
            return {
                "success": False,
                "error_type": "UNREACHABLE" if unreachable else "AUTH_FAILED",
                "message": (
                    f"Modem ONT {host} tidak terjangkau saat mencoba memperbarui WiFi."
                    if unreachable
                    else f"Gagal login ke modem ONT {host} saat mencoba memperbarui WiFi. Periksa kredensial admin modem."
                ),
            }

        try:
            pon_url = f"{base_url}/getpage.gch?pid=1002&nextpage=pon_net_wlan_conf1_t.gch"
            is_pon_wlan = False
            pon_html = ""
            try:
                r_pon = session.get(pon_url, headers=headers, timeout=8)
                if (
                    r_pon.status_code == 200
                    and "Frm_Logintoken" not in r_pon.text
                    and ("IF_PSKTAG" in r_pon.text or "WLAN_SSID0" in r_pon.text or "KeyPassphrase" in r_pon.text)
                ):
                    is_pon_wlan = True
                    pon_html = r_pon.text
            except Exception:
                is_pon_wlan = False

            if is_pon_wlan:
                tm = cls._parse_transfer_meaning(pon_html)
                token_match = re.search(r'session_token\s*=\s*[\'"]([^\'"]+)[\'"]', pon_html)
                session_token = token_match.group(1) if token_match else ""

                target_ssid = new_ssid.strip() if new_ssid else (tm.get("ESSID") or "")
                target_pass = new_wifi_password.strip() if new_wifi_password else (tm.get("KeyPassphrase") or tm.get("PreSharedKey") or "")
                beacon_type = tm.get("BeaconType") or "WPAand11i"
                if new_wifi_password and beacon_type not in ("WPA", "11i", "WPAand11i"):
                    beacon_type = "WPAand11i"

                payload_pon = {
                    "IF_ACTION": "apply",
                    "IF_CONFIGTAG": "Y",
                    "IF_PSKTAG": "Y" if (new_wifi_password or beacon_type in ("WPA", "11i", "WPAand11i")) else "N",
                    "IF_WEPKEYTAG": "N",
                    "IF_VIEWID": tm.get("WLAN_SSID0") or tm.get("IF_VIEWID") or "IGD.LD1.WLAN1",
                    "Enable": tm.get("Enable") or "1",
                    "ESSID": target_ssid,
                    "ESSIDHideEnable": tm.get("ESSIDHideEnable") or "0",
                    "MaxUserNum": tm.get("MaxUserNum") or "16",
                    "BeaconType": beacon_type,
                    "WPAAuthMode": tm.get("WPAAuthMode") or "PSKAuthentication",
                    "11iAuthMode": tm.get("11iAuthMode") or "PSKAuthentication",
                    "WPAEncryptType": tm.get("WPAEncryptType") or "TKIPandAESEncryption",
                    "11iEncryptType": tm.get("11iEncryptType") or "TKIPandAESEncryption",
                    "KeyPassphrase": target_pass,
                    "WPAGroupRekey": tm.get("WPAGroupRekey") or "0",
                    "_SESSION_TOKEN": session_token,
                }
                r_post = session.post(pon_url, data=payload_pon, headers=headers, timeout=12)
                if r_post.status_code != 200 or "Frm_Logintoken" in r_post.text:
                    return {"success": False, "message": "Sesi modem terputus saat menyimpan konfigurasi WiFi."}
                post_tm = cls._parse_transfer_meaning(r_post.text)
                err_str = (post_tm.get("IF_ERRORSTR") or "SUCC").upper()
                if err_str != "SUCC":
                    return {"success": False, "message": f"Modem menolak perubahan WiFi ({post_tm.get('IF_ERRORSTR')})."}
            else:
                if new_ssid:
                    try:
                        r_essid = session.get(f"{base_url}{WLAN_ESSID_PATH}", headers=headers, timeout=8)
                        token_match = re.search(r'session_token\s*=\s*[\'"]([^\'"]+)[\'"]', r_essid.text)
                        session_token = token_match.group(1) if token_match else ""

                        payload_ssid = {
                            "IF_ACTION": "apply",
                            "IF_CONFIGTAG": "Y",
                            "IF_VIEWID": "IGD.LD1.WLAN1",
                            "Enable": "1",
                            "ESSID": new_ssid.strip(),
                            "ESSIDHideEnable": "0",
                            "MaxUserNum": "32",
                            "_SESSION_TOKEN": session_token
                        }
                        r_p1 = session.post(f"{base_url}{WLAN_ESSID_PATH}", data=payload_ssid, headers=headers, timeout=12)
                        if r_p1.status_code != 200 or "Frm_Logintoken" in r_p1.text:
                            return {"success": False, "message": "Sesi modem terputus saat menyimpan SSID WiFi."}
                    except Exception as e:
                        return {"success": False, "message": f"Gagal mengirim SSID baru ke modem: {str(e)}"}

                if new_wifi_password:
                    try:
                        r_sec = session.get(f"{base_url}{WLAN_SECURITY_PATH}", headers=headers, timeout=8)
                        token_match_sec = re.search(r'session_token\s*=\s*[\'"]([^\'"]+)[\'"]', r_sec.text)
                        session_token_sec = token_match_sec.group(1) if token_match_sec else ""

                        payload_sec = {
                            "IF_ACTION": "apply",
                            "IF_CONFIGTAG": "Y",
                            "IF_PSKTAG": "Y",
                            "IF_VIEWID": "IGD.LD1.WLAN1",
                            "BeaconType": "WPAand11i",
                            "WPAAuthMode": "PSKAuthentication",
                            "11iAuthMode": "PSKAuthentication",
                            "WPAEncryptType": "TKIPandAESEncryption",
                            "11iEncryptType": "TKIPandAESEncryption",
                            "KeyPassphrase": new_wifi_password.strip(),
                            "WPAGroupRekey": "0",
                            "_SESSION_TOKEN": session_token_sec
                        }
                        r_p2 = session.post(f"{base_url}{WLAN_SECURITY_PATH}", data=payload_sec, headers=headers, timeout=12)
                        if r_p2.status_code != 200 or "Frm_Logintoken" in r_p2.text:
                            return {"success": False, "message": "Sesi modem terputus saat menyimpan Password WiFi."}
                    except Exception as e:
                        return {"success": False, "message": f"Gagal mengirim Password WiFi baru ke modem: {str(e)}"}
        finally:
            cls.logout(session, base_url, host)

        return {
            "success": True,
            "mode": "LIVE_EXECUTION",
            "message": f"Kredensial WiFi modem ONT {host} berhasil diperbarui langsung ke perangkat modem.",
            "nama_wifi": new_ssid,
            "password_wifi": new_wifi_password
        }

    @classmethod
    def set_mac_filter_block(
        cls,
        ip: str,
        user_admin: str,
        pass_admin: str,
        mac_address: str,
        block: bool = True,
        default_credentials: Optional[List[Tuple[str, str]]] = None
    ) -> Dict[str, Any]:
        """Menerapkan blokir / buka blokir MAC address fisik langsung pada hardware modem ONT ZTE GM220-S."""
        host = ip.strip()
        base_url = f"http://{host}"
        mac_clean = mac_address.strip().lower()

        session = requests.Session()
        headers = {
            "Host": host,
            "Referer": f"{base_url}/getpage.gch?pid=1002&nextpage=sec_macfilter_conf_t.gch",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }

        candidates = cls._build_candidates(user_admin, pass_admin, default_credentials)
        ok, unreachable = cls._login_with_candidates(session, base_url, host, candidates)
        if not ok:
            return {
                "success": False,
                "message": (
                    f"Modem ONT {host} tidak terjangkau saat mengatur filter MAC."
                    if unreachable
                    else f"Gagal login ke modem ONT {host} saat mengatur filter MAC."
                ),
            }

        try:
            endpoint = f"{base_url}/getpage.gch?pid=1002&nextpage=sec_macfilter_conf_t.gch"
            r_page = session.get(endpoint, headers=headers, timeout=8)
            page_html = r_page.text

            def _extract_tok(html_txt: str) -> str:
                m = re.search(r'session_token\s*=\s*[\'"](\d+)[\'"]', html_txt)
                return m.group(1) if m else ""

            def _extract_mac_map(html_txt: str) -> Dict[str, int]:
                rows = re.findall(
                    r'Transfer_meaning\s*\(\s*[\'"](?:Src)?MacAddr([0-9]+)[\'"]\s*,\s*[\'"]([^\'"]+)[\'"]\s*\)',
                    html_txt
                )
                mapping: Dict[str, int] = {}
                for idx_str, raw_m in rows:
                    norm = raw_m.replace(r"\x3a", ":").replace(r"\x3A", ":").strip().lower()
                    if norm and norm != "00:00:00:00:00:00":
                        mapping[norm] = int(idx_str)
                return mapping

            session_token = _extract_tok(page_html)
            is_f663_schema = "BlackModeset" in page_html or "BlackMode" in page_html
            normalized_existing = _extract_mac_map(page_html)

            if block:
                if mac_clean in normalized_existing:
                    return {"success": True, "message": f"MAC {mac_address} sudah aktif diblokir pada modem."}

                if is_f663_schema:
                    curr_mode_match = re.search(r'Transfer_meaning\s*\(\s*[\'"]BlackModeset[\'"]\s*,\s*[\'"]([0-9]+)[\'"]\s*\)', page_html)
                    curr_mode = curr_mode_match.group(1) if curr_mode_match else "0"
                    if curr_mode != "1":
                        r_enable = session.post(
                            endpoint,
                            data={
                                "IF_ACTION": "basic_apply",
                                "IF_INDEX": "",
                                "BlackModeset": "1",
                                "ZTE": "0",
                                "_SESSION_TOKEN": session_token,
                            },
                            headers=headers,
                            timeout=10,
                        )
                        session_token = _extract_tok(r_enable.text) or session_token

                    r_add = session.post(
                        endpoint,
                        data={
                            "IF_ACTION": "new",
                            "IF_INDEX": "-1",
                            "BlackModeset": "1",
                            "BlackMode": "1",
                            "MacAddr": mac_clean,
                            "_SESSION_TOKEN": session_token,
                        },
                        headers=headers,
                        timeout=10,
                    )
                    updated_map = _extract_mac_map(r_add.text)
                    if mac_clean not in updated_map:
                        return {"success": False, "message": f"Modem {host} menolak penambahan MAC Filter untuk {mac_address}."}
                else:
                    r_enable = session.post(
                        endpoint,
                        data={
                            "IF_ACTION": "basic_apply",
                            "MacFilterEnable": "1",
                            "MacFilterTarget": "Discard",
                            "_SESSION_TOKEN": session_token,
                        },
                        headers=headers,
                        timeout=10,
                    )
                    session_token = _extract_tok(r_enable.text) or session_token
                    session.post(
                        endpoint,
                        data={
                            "IF_ACTION": "new",
                            "IF_INDEX": "-1",
                            "Enable": "1",
                            "Type": "Bridge+Route",
                            "Protocol": "ALL",
                            "SrcMacAddr": mac_clean,
                            "DstMacAddr": "00:00:00:00:00:00",
                            "MacFilterTarget": "Discard",
                            "MacFilterEnable": "1",
                            "_SESSION_TOKEN": session_token,
                        },
                        headers=headers,
                        timeout=10,
                    )
                return {"success": True, "message": f"Perangkat MAC {mac_address} berhasil diblokir secara fisik di modem ONT."}
            else:
                if mac_clean not in normalized_existing:
                    return {"success": True, "message": f"MAC {mac_address} tidak ditemukan dalam daftar blokir modem."}

                del_idx = normalized_existing[mac_clean]
                session.post(
                    endpoint,
                    data={
                        "IF_ACTION": "delete",
                        "IF_INDEX": str(del_idx),
                        "_SESSION_TOKEN": session_token,
                    },
                    headers=headers,
                    timeout=10,
                )
                return {"success": True, "message": f"Blokir perangkat MAC {mac_address} berhasil dibuka pada modem ONT."}

        except Exception as e:
            return {"success": False, "message": f"Gagal mengeksekusi filter MAC modem: {str(e)}"}
        finally:
            try:
                cls.logout(session, base_url, host)
            except Exception:
                pass

    @classmethod
    def logout(cls, session: requests.Session, base_url: str, host: str) -> bool:
        """
        Mengirimkan perintah Logout resmi pada modem ZTE (GM220-S / F609 / F660 / F663 / F670).
        Membersihkan sesi server-side pada modem agar teknisi/admin NOC tidak terkena Session Lockout.
        """
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Referer": f"{base_url}/",
            "Connection": "close"
        }
        # Endpoint logout resmi ZTE
        endpoints = [
            # 1. ZTE F609 / F660 / GM220 standard logout
            ("POST", f"{base_url}/getpage.gch?pid=1002&nextpage=login.gch", {"logout": "1", "IF_ACTION": "logout"}),
            # 2. ZTE logout via root action
            ("POST", f"{base_url}/", {"action": "logout"}),
            # 3. ZTE template logout
            ("GET", f"{base_url}/getpage.gch?pid=1002", None),
            # 4. ZTE direct logout url
            ("GET", f"{base_url}/login.gch?action=logout", None)
        ]
        for method, url, data in endpoints:
            try:
                if method == "POST":
                    session.post(url, data=data, headers=headers, timeout=2)
                else:
                    session.get(url, headers=headers, timeout=2)
            except Exception:
                pass

        session.cookies.clear()
        return True

