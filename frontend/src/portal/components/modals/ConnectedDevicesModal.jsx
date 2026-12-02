import React, { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import {
  Users,
  Smartphone,
  Laptop,
  Wifi,
  Network,
  RefreshCw,
  X,
  ShieldCheck,
  CheckCircle2,
  Signal,
  Clock,
  HelpCircle,
  Ban,
  Unlock,
  AlertTriangle,
  Lock
} from 'lucide-react';
import { PortalWifiService } from '../../services/portalApi';

export function ConnectedDevicesModal({
  isOpen,
  onClose,
  devices,
  loading,
  scanning,
  onRefresh,
  onDeviceUpdate,
  lastUpdated
}) {
  const [internalDevices, setInternalDevices] = useState(devices || []);
  const [blockingMac, setBlockingMac] = useState(null);
  const [feedbackMsg, setFeedbackMsg] = useState(null);
  const [confirmModal, setConfirmModal] = useState({
    isOpen: false,
    device: null,
    isBlocking: true
  });

  // Sinkronkan state lokal setiap kali prop devices dari luar berubah
  useEffect(() => {
    if (devices) {
      setInternalDevices(devices);
    }
  }, [devices]);

  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        if (onClose) onClose();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const currentList = internalDevices;
  const onlineDevices = currentList.filter((d) => d.status === 'ONLINE' && !d.is_blocked);
  const blockedDevices = currentList.filter((d) => d.is_blocked);
  const offlineDevices = currentList.filter((d) => d.status !== 'ONLINE' && !d.is_blocked);

  const handleRequestConfirm = (dev) => {
    setConfirmModal({
      isOpen: true,
      device: dev,
      isBlocking: !dev.is_blocked
    });
  };

  const handleExecuteToggleBlock = async () => {
    const dev = confirmModal.device;
    if (!dev) return;

    setConfirmModal({ isOpen: false, device: null, isBlocking: true });
    setBlockingMac(dev.mac_address);
    setFeedbackMsg(null);
    try {
      const res = await PortalWifiService.toggleBlockDevice(dev.mac_address, !dev.is_blocked);
      if (res.ok) {
        const nextBlockedState = !dev.is_blocked;
        // Langsung perbarui state visual internal seketika
        setInternalDevices((prev) =>
          prev.map((item) =>
            item.mac_address === dev.mac_address
              ? { ...item, is_blocked: nextBlockedState, blocked_at: nextBlockedState ? new Date().toISOString() : null }
              : item
          )
        );

        setFeedbackMsg({
          type: 'success',
          text: res.data?.message || `Perangkat berhasil ${nextBlockedState ? 'diblokir' : 'dibuka blokirnya'}.`
        });
        if (onDeviceUpdate) {
          onDeviceUpdate(dev.mac_address, nextBlockedState);
        } else if (onRefresh) {
          onRefresh();
        }
      } else {
        setFeedbackMsg({
          type: 'error',
          text: res.data?.message || 'Gagal mengubah status blokir perangkat.'
        });
      }
    } catch (err) {
      console.error(err);
      setFeedbackMsg({ type: 'error', text: 'Terjadi kesalahan sistem saat menghubungi modem.' });
    } finally {
      setBlockingMac(null);
      setTimeout(() => setFeedbackMsg(null), 4000);
    }
  };

  const getDeviceIcon = (dev) => {
    const host = (dev.hostname || '').toLowerCase();
    const tipe = (dev.tipe_koneksi || '').toUpperCase();
    if (tipe === 'LAN') {
      return <Network className="w-4 h-4 text-emerald-600" />;
    }
    if (
      host.includes('laptop') ||
      host.includes('pc') ||
      host.includes('macbook') ||
      host.includes('desktop') ||
      host.includes('thinkpad') ||
      host.includes('computer')
    ) {
      return <Laptop className="w-4 h-4 text-blue-600" />;
    }
    return <Smartphone className="w-4 h-4 text-blue-600" />;
  };

  const getDeviceDisplayName = (dev) => {
    if (dev.hostname && dev.hostname.trim() && dev.hostname !== 'Perangkat N/A') {
      return dev.hostname;
    }
    return 'Perangkat Terhubung';
  };

  const modalContent = (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 pb-24 sm:p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="connected-devices-modal-title"
        className="w-full max-w-sm bg-white text-slate-800 rounded-2xl shadow-xl border border-slate-200 overflow-hidden flex flex-col relative select-none animate-in zoom-in-95 duration-150 max-h-[calc(100dvh-7.5rem)] sm:max-h-[85vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="p-3.5 sm:p-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/90 gap-2 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0 flex-1">
            <div className="w-9 h-9 sm:w-10 sm:h-10 rounded-xl bg-blue-600 text-white flex items-center justify-center shadow-xs shrink-0">
              <Smartphone className="w-5 h-5" />
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5 min-w-0">
                <h3 id="connected-devices-modal-title" className="text-sm sm:text-base font-bold text-slate-900 leading-tight line-clamp-2">
                  Perangkat Terhubung
                </h3>
                <span className="text-xs font-bold text-blue-600 shrink-0 whitespace-nowrap">
                  ({onlineDevices.length} aktif)
                </span>
              </div>
              <p className="text-[0.6875rem] sm:text-xs text-slate-500 font-medium mt-0.5 leading-tight truncate">
                Daftar perangkat dalam 1 jaringan modem Anda
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-lg bg-white hover:bg-slate-100 text-slate-400 hover:text-slate-600 flex items-center justify-center border border-slate-200 transition cursor-pointer shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Modal Action Bar (Refresh / Scan) */}
        <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs shrink-0">
          <span className="text-[0.6875rem] text-slate-500 font-medium">
            {lastUpdated ? `Diperbarui: ${lastUpdated}` : 'Memuat data jaringan...'}
          </span>
          <button
            type="button"
            onClick={onRefresh}
            disabled={scanning || loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 text-white font-bold text-[0.6875rem] hover:bg-blue-700 active:scale-95 transition disabled:opacity-50 cursor-pointer shadow-xs shrink-0 whitespace-nowrap"
          >
            <RefreshCw className={`w-3 h-3 ${scanning ? 'animate-spin' : ''}`} />
            <span>{scanning ? 'Memindai...' : 'Pindai Ulang'}</span>
          </button>
        </div>

        {/* Feedback Alert jika berhasil blokir/unblokir */}
        {feedbackMsg && (
          <div
            className={`mx-4 mt-3 p-3 rounded-xl flex items-center gap-2.5 text-xs font-semibold animate-in fade-in slide-in-from-top-1 shrink-0 ${
              feedbackMsg.type === 'success'
                ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                : 'bg-red-50 text-red-800 border border-red-200'
            }`}
          >
            {feedbackMsg.type === 'success' ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            ) : (
              <AlertTriangle className="w-4 h-4 text-red-600 shrink-0" />
            )}
            <span>{feedbackMsg.text}</span>
          </div>
        )}

        {/* Modal Body / Device List */}
        <div className="p-3 sm:p-4 overflow-y-auto space-y-3.5 flex-1">
          {loading && devices.length === 0 ? (
            <div className="space-y-2.5 animate-pulse">
              <div className="flex items-center justify-between px-1">
                <div className="w-28 h-3 bg-slate-200 rounded" />
                <div className="w-14 h-3 bg-slate-200 rounded" />
              </div>
              {[...Array(3)].map((_, i) => (
                <div
                  key={i}
                  className="p-3 rounded-xl bg-white border border-slate-100 shadow-2xs flex items-center justify-between gap-2.5"
                >
                  <div className="flex items-center gap-2.5 flex-1 min-w-0">
                    <div className="w-8 h-8 rounded-lg bg-slate-200 shrink-0" />
                    <div className="space-y-1.5 flex-1 min-w-0">
                      <div className="w-28 h-3.5 bg-slate-200 rounded" />
                      <div className="w-20 h-2.5 bg-slate-100 rounded" />
                    </div>
                  </div>
                  <div className="w-7 h-7 rounded-lg bg-slate-100 shrink-0" />
                </div>
              ))}
            </div>
          ) : devices.length === 0 ? (
            <div className="py-10 flex flex-col items-center justify-center text-center px-4">
              <div className="w-12 h-12 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center mb-2.5">
                <Wifi className="w-6 h-6" />
              </div>
              <h4 className="text-sm font-bold text-slate-800">Belum Ada Perangkat Terdeteksi</h4>
              <p className="text-xs text-slate-500 max-w-xs mt-1 leading-relaxed">
                Tekan tombol <b>Pindai Ulang</b> di atas untuk menarik data perangkat yang sedang tersambung di jaringan Anda.
              </p>
            </div>
          ) : (
            <>
              {/* Online Section */}
              <div className="space-y-2">
                <div className="flex items-center justify-between px-1">
                  <span className="text-[0.6875rem] font-bold uppercase tracking-wider text-slate-500">
                    Sedang Tersambung ({onlineDevices.length})
                  </span>
                  <span className="inline-flex items-center gap-1 text-[0.6875rem] text-emerald-600 font-semibold">
                    <CheckCircle2 className="w-3 h-3" />
                    Online
                  </span>
                </div>

                {onlineDevices.length === 0 ? (
                  <div className="p-3 rounded-xl bg-slate-50 text-slate-400 text-xs text-center">
                    Tidak ada perangkat aktif saat ini
                  </div>
                ) : (
                  <div className="space-y-2">
                    {onlineDevices.map((dev) => (
                      <div
                        key={dev.id || dev.mac_address}
                        className="p-3 rounded-xl bg-white border border-slate-100 shadow-2xs hover:border-blue-200 transition"
                      >
                        <div className="flex items-start justify-between gap-2.5">
                          {/* Sisi Kiri: Ikon & Identitas Perangkat */}
                          <div className="flex items-start gap-2.5 min-w-0 flex-1">
                            <div className="w-8 h-8 rounded-lg bg-blue-50 flex items-center justify-center shrink-0 mt-0.5">
                              {getDeviceIcon(dev)}
                            </div>
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-1.5 flex-wrap">
                                <span className="text-xs font-bold text-slate-900 truncate max-w-[140px] sm:max-w-[180px]">
                                  {getDeviceDisplayName(dev)}
                                </span>
                                <span className="text-[0.6875rem] font-medium text-slate-400 uppercase shrink-0">
                                  · {dev.tipe_koneksi || 'WIFI'}
                                </span>
                              </div>

                              {/* Hanya IP Address (fallback ke MAC jika IP belum teralokasi) */}
                              <div className="mt-1 text-[0.6875rem] text-slate-500 font-mono">
                                <span className="text-slate-600 font-medium">{dev.ip_address || dev.mac_address}</span>
                              </div>
                            </div>
                          </div>

                          {/* Sisi Kanan: Tombol Aksi & Indikator Sinyal */}
                          <div className="flex flex-col items-end gap-1.5 shrink-0">
                            <button
                              type="button"
                              onClick={() => handleRequestConfirm(dev)}
                              disabled={blockingMac === dev.mac_address}
                              title="Blokir akses internet perangkat ini"
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 text-[0.6875rem] font-bold active:scale-95 transition cursor-pointer disabled:opacity-50 min-w-[66px] justify-center"
                            >
                              {blockingMac === dev.mac_address ? (
                                <>
                                  <RefreshCw className="w-3 h-3 animate-spin" />
                                  <span>Proses...</span>
                                </>
                              ) : (
                                <>
                                  <Ban className="w-3.5 h-3.5" />
                                  <span>Blokir</span>
                                </>
                              )}
                            </button>

                            {dev.rssi !== null && dev.rssi !== undefined && (
                              <div className="inline-flex items-center gap-1 text-slate-400 text-[0.6875rem] font-mono font-medium">
                                <Signal className="w-3 h-3 text-blue-500" />
                                <span>{dev.rssi} dBm</span>
                              </div>
                            )}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Blocked Section (Perangkat yang Diblokir) */}
              {blockedDevices.length > 0 && (
                <div className="space-y-2 pt-2 border-t border-slate-100">
                  <div className="flex items-center justify-between px-1">
                    <span className="text-[0.6875rem] font-bold uppercase tracking-wider text-red-600 flex items-center gap-1">
                      <Lock className="w-3 h-3" />
                      Diblokir ({blockedDevices.length})
                    </span>
                    <span className="text-[0.6875rem] text-red-500 font-semibold">Akses Terputus</span>
                  </div>

                  <div className="space-y-2">
                    {blockedDevices.map((dev) => (
                      <div
                        key={dev.id || dev.mac_address}
                        className="p-3 rounded-xl bg-red-50/40 border border-red-100 shadow-2xs"
                      >
                        <div className="flex items-start justify-between gap-2.5">
                          <div className="flex items-start gap-2.5 min-w-0 flex-1 opacity-80">
                            <div className="w-8 h-8 rounded-lg bg-red-100 text-red-600 flex items-center justify-center shrink-0 mt-0.5">
                              <Ban className="w-4 h-4" />
                            </div>
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-1.5 flex-wrap">
                                <span className="text-xs font-bold text-slate-800 line-through decoration-red-400 truncate max-w-[140px] sm:max-w-[180px]">
                                  {getDeviceDisplayName(dev)}
                                </span>
                                <span className="px-1.5 py-0.2 rounded text-[0.6875rem] font-bold bg-red-100 text-red-700 uppercase shrink-0">
                                  Diblokir
                                </span>
                              </div>
                              <div className="mt-1 text-[0.6875rem] text-slate-500 font-mono">
                                <span className="text-slate-600 font-medium">{dev.ip_address || dev.mac_address}</span>
                              </div>
                            </div>
                          </div>

                          <div className="flex flex-col items-end gap-1.5 shrink-0">
                            <button
                              type="button"
                              onClick={() => handleRequestConfirm(dev)}
                              disabled={blockingMac === dev.mac_address}
                              title="Buka blokir perangkat ini agar dapat mengakses internet kembali"
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[0.6875rem] font-bold active:scale-95 transition cursor-pointer shadow-xs disabled:opacity-50 min-w-[84px] justify-center"
                            >
                              {blockingMac === dev.mac_address ? (
                                <>
                                  <RefreshCw className="w-3 h-3 animate-spin" />
                                  <span>Proses...</span>
                                </>
                              ) : (
                                <>
                                  <Unlock className="w-3.5 h-3.5" />
                                  <span>Buka Blokir</span>
                                </>
                              )}
                            </button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Offline / Riwayat Perangkat Terakhir */}
              {offlineDevices.length > 0 && (
                <div className="space-y-2 pt-2 border-t border-slate-100">
                  <div className="flex items-center justify-between px-1">
                    <span className="text-[0.6875rem] font-bold uppercase tracking-wider text-slate-400">
                      Riwayat Terhubung ({offlineDevices.length})
                    </span>
                    <span className="text-[0.6875rem] text-slate-400">Pernah Tersambung</span>
                  </div>

                  <div className="space-y-2 opacity-75">
                    {offlineDevices.map((dev) => (
                      <div
                        key={dev.id || dev.mac_address}
                        className="p-3 rounded-xl bg-slate-50/80 border border-slate-100"
                      >
                        <div className="flex items-start justify-between gap-2.5">
                          <div className="flex items-start gap-2.5 min-w-0 flex-1">
                            <div className="w-7 h-7 rounded-lg bg-slate-100 flex items-center justify-center shrink-0 text-slate-400 mt-0.5">
                              {getDeviceIcon(dev)}
                            </div>
                            <div className="min-w-0 flex-1">
                              <div className="text-xs font-semibold text-slate-600 truncate max-w-[140px] sm:max-w-[180px]">
                                {getDeviceDisplayName(dev)}
                              </div>
                              <div className="mt-1 text-[0.6875rem] text-slate-400 font-mono">
                                <span>{dev.ip_address || dev.mac_address}</span>
                              </div>
                            </div>
                          </div>

                          <div className="shrink-0">
                            <button
                              type="button"
                              onClick={() => handleRequestConfirm(dev)}
                              disabled={blockingMac === dev.mac_address}
                              title="Blokir perangkat ini"
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-red-50 text-slate-600 hover:text-red-600 text-[0.6875rem] font-bold transition cursor-pointer disabled:opacity-50 min-w-[66px] justify-center"
                            >
                              {blockingMac === dev.mac_address ? (
                                <>
                                  <RefreshCw className="w-3 h-3 animate-spin" />
                                  <span>Proses...</span>
                                </>
                              ) : (
                                <>
                                  <Ban className="w-3 h-3" />
                                  <span>Blokir</span>
                                </>
                              )}
                            </button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}

          {/* Info Card di Bagian Bawah Modal */}
          <div className="p-3 rounded-2xl bg-blue-50/70 border border-blue-100 flex items-start gap-2 text-xs text-blue-900 leading-relaxed">
            <ShieldCheck className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
            <p className="text-[0.6875rem] text-blue-800">
              Jika menemukan perangkat asing mencurigakan yang tidak Anda kenal, segera ubah <b>Kata Sandi WiFi</b> Anda di menu WiFi.
            </p>
          </div>
        </div>

        {/* ═══ MODAL KONFIRMASI KUSTOM (PENGGANTI WINDOW.CONFIRM BROWSER) ═══ */}
        {confirmModal.isOpen && confirmModal.device && (
          <div className="absolute inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150">
            <div className="w-full max-w-sm max-h-[90dvh] overflow-y-auto bg-white rounded-2xl shadow-2xl border border-slate-200 animate-in zoom-in-95 duration-150 p-5 text-left">
              <div className="flex items-center gap-3 mb-3">
                <div className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
                  confirmModal.isBlocking ? 'bg-red-100 text-red-600' : 'bg-emerald-100 text-emerald-600'
                }`}>
                  {confirmModal.isBlocking ? (
                    <Ban className="w-5 h-5" />
                  ) : (
                    <Unlock className="w-5 h-5" />
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <h4 className="text-sm font-black text-slate-900 leading-tight">
                    {confirmModal.isBlocking ? 'Blokir Akses Perangkat?' : 'Buka Blokir Perangkat?'}
                  </h4>
                  <p className="text-[0.6875rem] text-slate-500 font-medium truncate">
                    {getDeviceDisplayName(confirmModal.device)}
                  </p>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 mb-4 text-xs text-slate-600 leading-relaxed break-words">
                {confirmModal.isBlocking ? (
                  <>
                    Akses internet untuk perangkat <strong className="text-slate-800">{getDeviceDisplayName(confirmModal.device)}</strong> (<span className="font-mono text-[0.6875rem]">{confirmModal.device.mac_address}</span>) akan diputus secara langsung di modem.
                  </>
                ) : (
                  <>
                    Perangkat <strong className="text-slate-800">{getDeviceDisplayName(confirmModal.device)}</strong> (<span className="font-mono text-[0.6875rem]">{confirmModal.device.mac_address}</span>) akan diizinkan kembali terhubung ke jaringan internet WiFi.
                  </>
                )}
              </div>

              <div className="grid grid-cols-1 min-[300px]:grid-cols-2 gap-2 items-stretch">
                <button
                  type="button"
                  onClick={() => setConfirmModal({ isOpen: false, device: null, isBlocking: true })}
                  className="py-2 px-3 min-h-[42px] rounded-xl border border-slate-200 hover:bg-slate-100 text-slate-700 text-xs font-bold transition active:scale-95 cursor-pointer flex items-center justify-center whitespace-nowrap"
                >
                  Batal
                </button>
                <button
                  type="button"
                  onClick={handleExecuteToggleBlock}
                  className={`py-2 px-3 min-h-[42px] rounded-xl text-white text-xs font-bold shadow-md transition active:scale-95 cursor-pointer flex items-center justify-center gap-1.5 whitespace-nowrap ${
                    confirmModal.isBlocking ? 'bg-red-600 hover:bg-red-700' : 'bg-emerald-600 hover:bg-emerald-700'
                  }`}
                >
                  {confirmModal.isBlocking ? (
                    <>
                      <Ban className="w-3.5 h-3.5 shrink-0" />
                      <span>Ya, Blokir</span>
                    </>
                  ) : (
                    <>
                      <Unlock className="w-3.5 h-3.5 shrink-0" />
                      <span>Buka Blokir</span>
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );

  return typeof document !== 'undefined'
    ? createPortal(modalContent, document.body)
    : modalContent;
}

export default ConnectedDevicesModal;
