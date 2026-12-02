import React, { useState, useEffect } from 'react';
import {
  Wifi,
  Lock,
  Eye,
  EyeOff,
  Save,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Bell,
  Smartphone,
  Copy,
  Check,
  ShieldCheck,
  Radio,
  KeyRound,
  ChevronDown,
  ChevronUp,
  Info
} from 'lucide-react';
import { PortalWifiService } from '../../services/portalApi';
import { PortalActiveMascot } from '../common/PortalActiveMascot';
import { PortalHeader } from '../layout/PortalHeader';
import { PortalToastNotification } from '../common/PortalToastNotification';
import { Users } from 'lucide-react';
import { ConnectedDevicesModal } from '../modals/ConnectedDevicesModal';

export function PortalWifiTab({ customer, dashboardData, onNavigate, onOpenNotifications, hasUnreadNotifications }) {
  // Current WiFi Info
  const [currentWifi, setCurrentWifi] = useState({
    nama_wifi: dashboardData?.customer?.nama_wifi || customer?.nama_wifi || '',
    password_wifi: customer?.password_wifi || '',
    is_connected_to_home_wifi:
      dashboardData?.customer?.is_connected_to_home_wifi ??
      customer?.is_connected_to_home_wifi ??
      false,
    client_ip: '',
    ip_router: customer?.ip_router || ''
  });
  const [fetchingWifi, setFetchingWifi] = useState(true);
  const [needsLocationGps, setNeedsLocationGps] = useState(false);
  const [showCurrentPassword, setShowCurrentPassword] = useState(false);
  const [copied, setCopied] = useState(false);

  // Form State
  const [namaWifi, setNamaWifi] = useState('');
  const [passwordWifi, setPasswordWifi] = useState('');
  const [konfirmasiPassword, setKonfirmasiPassword] = useState('');
  const [showPasswordNew, setShowPasswordNew] = useState(false);
  const [showPasswordConfirm, setShowPasswordConfirm] = useState(false);
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [toast, setToast] = useState({ show: false, message: '', type: 'success', title: '' });

  // State Modal Perangkat Terhubung
  const [showDevicesModal, setShowDevicesModal] = useState(false);
  const [devicesList, setDevicesList] = useState([]);
  const [loadingDevices, setLoadingDevices] = useState(false);
  const [scanningDevices, setScanningDevices] = useState(false);
  const [lastDeviceUpdate, setLastDeviceUpdate] = useState('');

  const fetchConnectedDevices = async () => {
    setLoadingDevices(true);
    try {
      const res = await PortalWifiService.getConnectedDevices();
      if (res.ok && res.data) {
        setDevicesList(res.data.devices || []);
        const now = new Date();
        setLastDeviceUpdate(now.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' }) + ' WIB');
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoadingDevices(false);
    }
  };

  const handleScanDevices = async () => {
    setScanningDevices(true);
    try {
      const res = await PortalWifiService.scanConnectedDevices();
      if (res.ok && res.data) {
        setDevicesList(res.data.devices || []);
        const now = new Date();
        setLastDeviceUpdate(now.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' }) + ' WIB');
      }
    } catch (e) {
      console.error(e);
    } finally {
      setScanningDevices(false);
    }
  };

  const handleDeviceStatusUpdate = (macAddress, isBlocked) => {
    setDevicesList((prev) =>
      prev.map((dev) =>
        dev.mac_address === macAddress
          ? { ...dev, is_blocked: isBlocked, blocked_at: isBlocked ? new Date().toISOString() : null }
          : dev
      )
    );
  };

  const openDevicesModal = () => {
    setShowDevicesModal(true);
    fetchConnectedDevices();
  };

  const probeLocalGateway = async (ipRouter) => {
    if (!ipRouter) return false;
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 1500);
      await fetch(`http://${ipRouter}/`, {
        mode: 'no-cors',
        cache: 'no-store',
        signal: controller.signal
      });
      clearTimeout(timer);
      return true;
    } catch {
      return false;
    }
  };

  const fetchWifiDetails = async () => {
    setFetchingWifi(true);
    try {
      const res = await PortalWifiService.getWifi();
      if (res.ok && res.data) {
        let isConnected = Boolean(res.data.is_connected_to_home_wifi);

        // Opsi A: Verifikasi langsung dari AndroidBridge (jika dibuka di Aplikasi Android)
        if (typeof window !== 'undefined' && window.AndroidBridge?.getConnectedSsid) {
          try {
            const normalizeSsid = (s) => String(s || '').trim().replace(/\s+/g, ' ').toLowerCase();
            const androidSsid = normalizeSsid(window.AndroidBridge.getConnectedSsid());
            const targetSsid = normalizeSsid(res.data.nama_wifi);
            setNeedsLocationGps(!androidSsid);
            // Di Android, wajib cocokkan SSID persis (jangan fallback ke canReachGateway)
            isConnected = Boolean(androidSsid && targetSsid && androidSsid === targetSsid);
          } catch {
            isConnected = false;
            setNeedsLocationGps(false);
          }
        } else if (!isConnected && res.data.ip_router) {
          setNeedsLocationGps(false);
          // Opsi B: Local gateway probe hanya untuk browser non-Android
          isConnected = await probeLocalGateway(res.data.ip_router);
        }

        setCurrentWifi({
          ...res.data,
          is_connected_to_home_wifi: isConnected
        });
        setNamaWifi(res.data.nama_wifi || '');
      }
    } catch (e) {
      console.error(e);
    } finally {
      setFetchingWifi(false);
    }
  };

  useEffect(() => {
    fetchWifiDetails();
  }, []);

  const handleCopyPassword = () => {
    if (!currentWifi.password_wifi) return;
    navigator.clipboard.writeText(currentWifi.password_wifi);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleChangeWifi = async (e) => {
    e.preventDefault();
    setLoading(true);

    if (!currentWifi.is_connected_to_home_wifi) {
      setToast({
        show: true,
        type: 'error',
        title: 'Belum Tersambung',
        message: 'Perangkat Anda belum tersambung ke WiFi rumah ini. Sambungkan WiFi HP Anda terlebih dahulu!'
      });
      setLoading(false);
      return;
    }

    if (passwordWifi !== konfirmasiPassword) {
      setToast({
        show: true,
        type: 'error',
        title: 'Tidak Cocok',
        message: 'Konfirmasi kata sandi tidak cocok!'
      });
      setLoading(false);
      return;
    }

    try {
      const payload = {
        nama_wifi: namaWifi,
        password_wifi: passwordWifi,
        konfirmasi_password: konfirmasiPassword
      };

      const res = await PortalWifiService.changeWifi(payload);
      if (res.ok && res.data.ok) {
        setToast({
          show: true,
          type: 'success',
          title: 'WiFi Diperbarui',
          message: res.data.message || 'Nama & Kata Sandi WiFi berhasil diperbarui!'
        });
        setPasswordWifi('');
        setKonfirmasiPassword('');
        // Refresh data terbaru
        fetchWifiDetails();
      } else {
        setToast({
          show: true,
          type: 'error',
          title: 'Gagal Memperbarui',
          message: res.data?.message || 'Gagal mengubah pengaturan WiFi.'
        });
      }
    } catch (err) {
      setToast({
        show: true,
        type: 'error',
        title: 'Kesalahan Sistem',
        message: 'Gagal menghubungi server.'
      });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex-1 h-full min-h-0 flex flex-col bg-[#EEF2F6] text-slate-900 relative">
      {/* ═══ HEADER BIRU TERPADU DENGAN JUDUL HALAMAN AKTIF ═══ */}
      <PortalHeader
        showNotificationDot={hasUnreadNotifications}
        onNotificationClick={onOpenNotifications}
        title="Kelola WiFi Rumah"
        subtitle="Pengaturan nama & sandi"
        dashboardData={dashboardData}
        customer={customer}
      />

      {/* ═══ KONTEN DENGAN SCROLL-AREA & NEGATIVE MARGIN (-mt-18) ═══ */}
      <main className="scroll-area -mt-18 flex-1 overflow-y-auto relative z-10">
        <div className="px-3.5 pb-24 space-y-3">

          {/* ═══ CARD 1: INFORMASI WIFI AKTIF ═══ */}
          <section className="bg-white rounded-xl shadow-xs overflow-hidden border border-slate-200/90 p-4">
            <div className="flex items-center justify-between mb-3 pb-2.5 border-b border-slate-100">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center shrink-0">
                  <Wifi className="w-4 h-4" />
                </div>
                <span className="text-xs font-bold text-slate-900 leading-tight">
                  Status WiFi Rumah
                </span>
              </div>
              <button
                type="button"
                onClick={fetchWifiDetails}
                aria-label="Muat ulang informasi WiFi"
                className="w-7 h-7 rounded-lg bg-slate-50 hover:bg-slate-100 border border-slate-200 flex items-center justify-center text-slate-500 hover:text-blue-600 transition cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${fetchingWifi ? 'animate-spin' : ''}`} />
              </button>
            </div>

            <div className="divide-y divide-slate-100 text-xs">
              {/* Nama WiFi / SSID */}
              <div className="flex items-center justify-between gap-3 py-2.5">
                <span className="text-slate-500 font-medium shrink-0">Nama WiFi (SSID)</span>
                {fetchingWifi && !currentWifi.nama_wifi ? (
                  <div className="w-28 h-4 bg-slate-200 rounded animate-pulse" />
                ) : (
                  <span className="font-bold text-slate-900 font-mono text-xs sm:text-sm truncate text-right min-w-0">
                    {currentWifi.nama_wifi || '-'}
                  </span>
                )}
              </div>

              {/* Kata Sandi WiFi Sekarang */}
              <div className="flex items-center justify-between gap-3 py-2.5">
                <span className="text-slate-500 font-medium shrink-0">Kata Sandi Sekarang</span>
                {fetchingWifi && !currentWifi.password_wifi ? (
                  <div className="w-24 h-4 bg-slate-200 rounded animate-pulse" />
                ) : (
                  <div className="flex items-center gap-1.5 min-w-0 justify-end">
                    <span className="font-mono font-bold text-slate-900 text-xs sm:text-sm truncate">
                      {showCurrentPassword ? currentWifi.password_wifi || '-' : '••••••••'}
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowCurrentPassword(!showCurrentPassword)}
                      className="p-1 rounded-md text-slate-400 hover:text-slate-700 cursor-pointer shrink-0"
                      aria-label="Lihat kata sandi"
                    >
                      {showCurrentPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                    <button
                      type="button"
                      onClick={handleCopyPassword}
                      className="p-1 rounded-md text-blue-600 hover:text-blue-800 cursor-pointer shrink-0"
                      aria-label="Salin kata sandi"
                      title="Salin Kata Sandi"
                    >
                      {copied ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
                    </button>
                  </div>
                )}
              </div>

              {/* Status Lokasi Sambungan (Dalam WiFi Rumah / Luar Jangkauan) */}
              <div className="flex items-center justify-between gap-3 py-2.5">
                <span className="text-slate-500 font-medium shrink-0">Status Sambungan:</span>
                {fetchingWifi && !currentWifi.client_ip ? (
                  <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 text-right">
                    <RefreshCw className="w-3.5 h-3.5 animate-spin text-blue-500 shrink-0" />
                    <span>Memeriksa sambungan...</span>
                  </span>
                ) : currentWifi.is_connected_to_home_wifi ? (
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-600 text-right">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                    <span>Tersambung di WiFi Rumah</span>
                  </span>
                ) : (
                  <div className="flex flex-col items-end gap-0.5 min-w-0">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-rose-600">
                      <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                      <span>Tidak Tersambung</span>
                    </span>
                    {needsLocationGps && (
                      <span className="text-[0.6875rem] text-slate-500 text-right">
                        Aktifkan Lokasi (GPS) HP untuk verifikasi WiFi
                      </span>
                    )}
                  </div>
                )}
              </div>
            </div>

            {/* Tombol Cepat: Cek Siapa Saja Yang Terhubung */}
            <div className="mt-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={openDevicesModal}
                className="w-full py-2.5 px-3 rounded-lg bg-blue-50/70 hover:bg-blue-100/70 text-blue-700 text-xs font-semibold flex flex-wrap items-center justify-between gap-2 transition active:scale-[0.98] cursor-pointer text-left"
              >
                <div className="flex items-center gap-2 min-w-0 flex-1">
                  <div className="w-6 h-6 rounded-md bg-blue-600 text-white flex items-center justify-center shrink-0">
                    <Smartphone className="w-3.5 h-3.5" />
                  </div>
                  <span className="leading-snug">Lihat Siapa Saja Yang Terhubung</span>
                </div>
                <span className="text-[0.6875rem] font-bold text-blue-700 shrink-0 whitespace-nowrap">
                  Cek Sekarang →
                </span>
              </button>
            </div>
          </section>

          {/* ═══ CARD 2: PENGATURAN GANTI NAMA & KATA SANDI (COLLAPSIBLE DROPDOWN) ═══ */}
          <section className="bg-white rounded-xl shadow-xs border border-slate-200/90 overflow-hidden">
            {/* Header Accordion / Toggle Button */}
            <button
              type="button"
              onClick={() => setIsFormOpen(!isFormOpen)}
              className="w-full p-3.5 flex items-center justify-between text-left hover:bg-slate-50/70 transition cursor-pointer"
            >
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg flex items-center justify-center bg-blue-50 text-blue-600 shrink-0">
                  <KeyRound className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-xs font-bold text-slate-900 leading-tight">Ubah Nama &amp; Kata Sandi WiFi</h3>
                  <p className="text-[0.6875rem] text-slate-500 font-medium">Pengaturan mandiri SSID dan kata sandi modem</p>
                </div>
              </div>
              <div className="w-7 h-7 rounded-lg bg-slate-100 flex items-center justify-center text-slate-600 shrink-0">
                {isFormOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </div>
            </button>

            {/* Konten Formulir & Banner Edukasi Terpadu (Ditampilkan saat isFormOpen true) */}
            {isFormOpen && (
              <div className="border-t border-slate-100">
                {/* ═══ SATU BANNER INFORMASI TERPADU ═══ */}
                <div className="p-3.5 bg-blue-50/60 space-y-1.5 border-b border-blue-100/60">
                  <div className="flex items-start gap-2">
                    <Info className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
                    <div className="min-w-0">
                      <span className="text-xs font-bold text-blue-900 block">Petunjuk Penggantian WiFi:</span>
                      <ul className="text-xs text-blue-800/90 space-y-1 mt-1 leading-relaxed">
                        <li>
                          <strong>1. Sebelum Ganti:</strong> Pastikan HP Anda terhubung ke sinyal WiFi rumah ini (tidak dapat diubah dari luar jangkauan).
                        </li>
                        <li>
                          <strong>2. Setelah Ganti:</strong> Seluruh HP &amp; laptop di rumah akan terputus sesaat. Cukup sambungkan kembali dengan sandi yang baru.
                        </li>
                      </ul>
                    </div>
                  </div>
                </div>

                {/* Form Wrapper dengan Maskot Overlay Jika Belum Tersambung */}
                <div className="relative min-h-[300px]">
                  <form onSubmit={handleChangeWifi} className="p-4 pt-2 space-y-3.5 text-xs font-semibold">
                    <div className="space-y-1.5">
                      <label className="text-gray-700 block">Nama WiFi (SSID) Baru</label>
                      <div className="relative">
                        <Wifi className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" />
                        <input
                          type="text"
                          required
                          disabled={!currentWifi.is_connected_to_home_wifi}
                          value={namaWifi}
                          onChange={(e) => setNamaWifi(e.target.value)}
                          placeholder="Contoh: WiFi-Keluarga-Berkah"
                          className="w-full pl-9 pr-3 py-2.5 min-h-[44px] rounded-xl bg-gray-50 border border-gray-200 text-sm sm:text-xs text-gray-900 focus:outline-none focus:border-blue-600 focus:bg-white transition disabled:bg-gray-100 disabled:text-gray-400 disabled:cursor-not-allowed"
                        />
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      <label className="text-gray-700 block">Kata Sandi WiFi Baru (Minimal 8 Karakter)</label>
                      <div className="relative">
                        <Lock className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" />
                        <input
                          type={showPasswordNew ? 'text' : 'password'}
                          required
                          disabled={!currentWifi.is_connected_to_home_wifi}
                          minLength={8}
                          autoComplete="new-password"
                          value={passwordWifi}
                          onChange={(e) => setPasswordWifi(e.target.value)}
                          placeholder="Minimal 8 karakter kombinasi"
                          className="w-full pl-9 pr-10 py-2.5 min-h-[44px] rounded-xl bg-gray-50 border border-gray-200 text-sm sm:text-xs text-gray-900 font-mono focus:outline-none focus:border-blue-600 focus:bg-white transition disabled:bg-gray-100 disabled:text-gray-400 disabled:cursor-not-allowed"
                        />
                        <button
                          type="button"
                          disabled={!currentWifi.is_connected_to_home_wifi}
                          onClick={() => setShowPasswordNew(!showPasswordNew)}
                          className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 p-1 cursor-pointer disabled:pointer-events-none"
                        >
                          {showPasswordNew ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                        </button>
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      <label className="text-gray-700 block">Konfirmasi Kata Sandi Baru</label>
                      <div className="relative">
                        <Lock className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" />
                        <input
                          type={showPasswordConfirm ? 'text' : 'password'}
                          required
                          disabled={!currentWifi.is_connected_to_home_wifi}
                          minLength={8}
                          autoComplete="new-password"
                          value={konfirmasiPassword}
                          onChange={(e) => setKonfirmasiPassword(e.target.value)}
                          placeholder="Ketik ulang kata sandi baru"
                          className="w-full pl-9 pr-10 py-2.5 min-h-[44px] rounded-xl bg-gray-50 border border-gray-200 text-sm sm:text-xs text-gray-900 font-mono focus:outline-none focus:border-blue-600 focus:bg-white transition disabled:bg-gray-100 disabled:text-gray-400 disabled:cursor-not-allowed"
                        />
                        <button
                          type="button"
                          disabled={!currentWifi.is_connected_to_home_wifi}
                          onClick={() => setShowPasswordConfirm(!showPasswordConfirm)}
                          className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 p-1 cursor-pointer disabled:pointer-events-none"
                        >
                          {showPasswordConfirm ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                        </button>
                      </div>
                    </div>

                    <button
                      type="submit"
                      disabled={loading || !currentWifi.is_connected_to_home_wifi}
                      className="w-full mt-2 py-3 px-4 min-h-[44px] rounded-xl text-white font-bold text-xs shadow-md active:scale-[0.99] transition flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed disabled:pointer-events-none"
                      style={{ background: '#2563eb' }}
                    >
                      {loading ? (
                        <RefreshCw className="w-4 h-4 animate-spin" />
                      ) : (
                        <>
                          <Save className="w-4 h-4" />
                          <span>Simpan Perubahan WiFi</span>
                        </>
                      )}
                    </button>
                  </form>

                  {/* ═══ OVERLAY MASKOT: JIKA BELUM TERSAMBUNG KE MODEM WIFI ═══ */}
                  {!currentWifi.is_connected_to_home_wifi && (
                    <div className="absolute inset-0 z-20 backdrop-blur-md bg-white/95 flex flex-col items-center justify-center px-4 py-5 text-center animate-in fade-in duration-300 rounded-b-xl">
                      <div className="w-24 h-20 sm:w-28 sm:h-24 mb-1 drop-shadow-md">
                        <PortalActiveMascot
                          mascotKey="security"
                          className="w-full h-full"
                        />
                      </div>
                      <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-blue-50 border border-blue-200 text-blue-800 text-[0.6875rem] sm:text-[0.6875rem] font-black uppercase tracking-wider mb-2">
                        <ShieldCheck className="w-3.5 h-3.5 text-blue-600 shrink-0" />
                        <span>Proteksi Keamanan WiFi</span>
                      </div>
                      <h4 className="text-sm font-black text-gray-900 mb-1.5 leading-snug">
                        Anda Belum Tersambung ke Modem WiFi
                      </h4>
                      <p className="text-xs text-gray-600 max-w-xs leading-relaxed mb-4 font-normal">
                        Jalur 1: Sambungkan HP ke WiFi rumah ini lalu cek ulang sambungan. Jalur 2: Jika internet/modem rumah sedang mati, gunakan data seluler untuk melapor gangguan.
                      </p>
                      <div className={`grid ${onNavigate ? 'grid-cols-1 min-[320px]:grid-cols-2' : 'grid-cols-1'} gap-2 items-stretch w-full max-w-xs`}>
                        <button
                          type="button"
                          onClick={fetchWifiDetails}
                          className="inline-flex items-center justify-center gap-1.5 px-3 py-2.5 min-h-[42px] rounded-xl text-white font-bold text-xs shadow-md active:scale-95 transition cursor-pointer whitespace-nowrap"
                          style={{ background: '#2563eb' }}
                        >
                          <RefreshCw className={`w-3.5 h-3.5 shrink-0 ${fetchingWifi ? 'animate-spin' : ''}`} />
                          <span>Cek Ulang</span>
                        </button>
                        {onNavigate && (
                          <button
                            type="button"
                            onClick={() => onNavigate('kendala')}
                            className="inline-flex items-center justify-center gap-1.5 px-3 py-2.5 min-h-[42px] rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 font-bold text-xs shadow-2xs active:scale-95 transition cursor-pointer whitespace-nowrap"
                          >
                            <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                            <span>Lapor Kendala</span>
                          </button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}
          </section>

        </div>
      </main>

      {/* ═══ MODAL POP-UP PERANGKAT TERHUBUNG MODEM ONT ═══ */}
      <ConnectedDevicesModal
        isOpen={showDevicesModal}
        onClose={() => setShowDevicesModal(false)}
        devices={devicesList}
        loading={loadingDevices}
        scanning={scanningDevices}
        onRefresh={handleScanDevices}
        onDeviceUpdate={handleDeviceStatusUpdate}
        lastUpdated={lastDeviceUpdate}
      />

      {/* ═══ TOAST NOTIFIKASI MELAYANG (DI ATAS BOTTOM NAV) ═══ */}
      <PortalToastNotification
        show={toast.show}
        type={toast.type}
        title={toast.title}
        message={toast.message}
        onClose={() => setToast((prev) => ({ ...prev, show: false }))}
      />
    </div>
  );
}

export default PortalWifiTab;

