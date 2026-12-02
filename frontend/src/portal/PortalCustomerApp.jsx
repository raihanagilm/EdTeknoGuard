import React, { useState, useEffect, useRef, lazy, Suspense } from 'react';
import {
  PortalNavbar,
  PortalBottomNav
} from './components/layout/PortalNavigation';
import { PortalLoginView } from './components/auth/PortalAuthView';
import { PortalResetPasswordView } from './components/auth/PortalResetPasswordView';
import { PortalDashboardTab } from './components/dashboard/PortalDashboardTab';
import {
  PortalAuthService,
  PortalDashboardService,
  PortalKendalaService,
  PortalPembayaranService,
  PortalProfilService
} from './services/portalApi';
import { PortalErrorView } from './components/common/PortalErrorView';
import { PortalSemanticSkeleton } from './components/common/PortalSemanticSkeleton';
import { checkHasUnreadNotifications } from './utils/notificationUtils';
import { showDesktopNotification, autoRequestDesktopNotificationPermission } from '../utils/webNotification';
import { RefreshCw } from 'lucide-react';
import { queryClient } from '../lib/queryClient';
import { portalKeys, usePortalDashboardQuery } from './hooks/usePortalQueries';

const lazyPortalNamed = (loader, exportName) =>
  lazy(() => loader().then((m) => ({ default: m[exportName] })));

const PortalNotificationsPage = lazyPortalNamed(() => import('./components/notifications/PortalNotificationsPage'), 'PortalNotificationsPage');
const PortalTicketsTab = lazyPortalNamed(() => import('./components/tickets/PortalTicketsTab'), 'PortalTicketsTab');
const PortalWifiTab = lazyPortalNamed(() => import('./components/wifi/PortalWifiTab'), 'PortalWifiTab');
const PortalQuotaTab = lazyPortalNamed(() => import('./components/quota/PortalQuotaTab'), 'PortalQuotaTab');
const PortalProfileTab = lazyPortalNamed(() => import('./components/profile/PortalProfileTab'), 'PortalProfileTab');
const PortalPaymentTab = lazyPortalNamed(() => import('./components/payment/PortalPaymentTab'), 'PortalPaymentTab');
const PortalLegalPage = lazyPortalNamed(() => import('./components/legal/PortalLegalPage'), 'PortalLegalPage');

const PORTAL_SWR_KEY = 'mytekno_swr_session';
const PORTAL_SWR_TTL_MS = 10 * 60 * 1000;

const readPortalSwrSession = () => {
  try {
    const raw = sessionStorage.getItem(PORTAL_SWR_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed.ts !== 'number' || (Date.now() - parsed.ts) > PORTAL_SWR_TTL_MS) {
      return null;
    }
    if (!parsed.customer || !parsed.customer.id_pelanggan) return null;
    return parsed;
  } catch (_) {
    return null;
  }
};

const writePortalSwrSession = (customerData, dashData) => {
  try {
    if (!customerData || !customerData.id_pelanggan) return;
    sessionStorage.setItem(PORTAL_SWR_KEY, JSON.stringify({
      ts: Date.now(),
      customer: customerData,
      dashboardData: dashData || null
    }));
  } catch (_) {}
};

const clearPortalSwrSession = () => {
  try {
    sessionStorage.removeItem(PORTAL_SWR_KEY);
  } catch (_) {}
};

export function PortalCustomerApp() {
  const initialSwrRef = useRef(readPortalSwrSession());
  const initialSwr = initialSwrRef.current;

  const [isAuthenticated, setIsAuthenticated] = useState(() => Boolean(initialSwr));
  const [viewState, setViewState] = useState(() => (initialSwr ? 'app' : 'login')); // 'login' | 'reset' | 'app' | 'error'
  const getPortalTabFromPath = (path) => {
    const clean = path.replace(/^\/+|\/+$/g, '').toLowerCase();
    const parts = clean.split('/');
    if (parts.length === 1 && (parts[0] === 'mytekno' || parts[0] === 'teknocust' || parts[0] === 'portal')) {
      const saved = localStorage.getItem('mytekno_active_tab');
      if (saved && ['beranda', 'kendala', 'wifi', 'kuota', 'profil', 'pembayaran', 'notifikasi'].includes(saved)) {
        return saved;
      }
      return 'beranda';
    }
    if (parts.length >= 2 && (parts[0] === 'mytekno' || parts[0] === 'teknocust' || parts[0] === 'portal')) {
      const sub = parts[1];
      if (['beranda', 'kendala', 'wifi', 'kuota', 'profil', 'pembayaran', 'notifikasi'].includes(sub)) {
        return sub;
      }
      if (['kebijakan-privasi', 'privasi', 'privacy-policy', 'syarat-ketentuan', 'terms'].includes(sub)) {
        return sub;
      }
      if (['login', 'masuk', 'auth', 'daftar'].includes(sub)) {
        return 'beranda';
      }
      return '404_not_found';
    }
    return '404_not_found';
  };

  const [activeTab, setActiveTab] = useState(() => getPortalTabFromPath(window.location.pathname)); // 'beranda' | 'kendala' | 'wifi' | 'kuota' | 'profil' | '404_not_found'
  const [customer, setCustomer] = useState(() => initialSwr?.customer || null);
  const [dashboardData, setDashboardData] = useState(() => initialSwr?.dashboardData || null);
  const [loading, setLoading] = useState(() => !initialSwr);
  const [hasUnreadNotifications, setHasUnreadNotifications] = useState(false);
  const [paymentSubTab, setPaymentSubTab] = useState('tagihan');
  const isFetchingDashboardRef = useRef(false);
  const isRefreshingUnreadRef = useRef(false);
  const latestContextRef = useRef({ customer: null, dashboardData: null });

  useEffect(() => {
    latestContextRef.current = { customer, dashboardData };
  }, [customer, dashboardData]);

  // Minta izin notifikasi desktop langsung ke peramban secara otomatis
  useEffect(() => {
    if (isAuthenticated) {
      autoRequestDesktopNotificationPermission();
    }
  }, [isAuthenticated]);

  const switchTab = (tab, updateUrl = true, options = {}) => {
    setActiveTab(tab);
    if (tab && tab !== '404_not_found') {
      try {
        localStorage.setItem('mytekno_active_tab', tab);
      } catch (_) {}
    }
    if (updateUrl && tab !== '404_not_found') {
      const prefix = window.location.pathname.startsWith('/mytekno')
        ? '/mytekno'
        : (window.location.pathname.startsWith('/portal') ? '/portal' : '/teknocust');
      const newUrl = tab === 'beranda' ? prefix : `${prefix}/${tab}`;
      if (window.location.pathname !== newUrl) {
        window.history.pushState({}, '', newUrl);
      }
    }
    // Selalu ambil data terbaru database saat membuka tab beranda atau kuota
    if (!options.skipDashboardFetch && (tab === 'beranda' || tab === 'kuota')) {
      fetchDashboard();
    }
  };

  useEffect(() => {
    const handlePopState = () => {
      const tab = getPortalTabFromPath(window.location.pathname);
      setActiveTab(tab);
      if (tab === 'beranda' || tab === 'kuota') {
        fetchDashboard();
      }
    };
    window.addEventListener('popstate', handlePopState);

    // Daftarkan window.navigateToTab untuk navigasi deep-linking notifikasi Android
    window.navigateToTab = (tab = 'beranda') => {
      const normalizedTab = String(tab).toLowerCase();
      if (normalizedTab === 'tiket' || normalizedTab === 'kendala') {
        switchTab('kendala');
      } else if (normalizedTab === 'pembayaran' || normalizedTab === 'tagihan' || normalizedTab === 'payment') {
        switchTab('pembayaran');
      } else if (['wifi', 'kuota', 'profil', 'notifikasi', 'beranda'].includes(normalizedTab)) {
        switchTab(normalizedTab);
      } else {
        switchTab('beranda');
      }
    };

    return () => {
      window.removeEventListener('popstate', handlePopState);
      delete window.navigateToTab;
    };
  }, []);

  const fetchSession = async (silent = false) => {
    if (!silent) {
      setLoading(true);
    }
    try {
      const [meOutcome, dashOutcome] = await Promise.allSettled([
        PortalAuthService.me(),
        PortalDashboardService.getDashboard()
      ]);
      const res = meOutcome.status === 'fulfilled' ? meOutcome.value : null;
      const dashRes = dashOutcome.status === 'fulfilled' ? dashOutcome.value : null;

      if (res?.ok && res.data?.authenticated && res.data.customer) {
        let mergedCustomer = res.data.customer;
        let nextDash = null;
        if (dashRes?.ok && dashRes.data?.ok) {
          nextDash = dashRes.data;
          setDashboardData(nextDash);
          queryClient.setQueryData(portalKeys.dashboard(), nextDash);
          if (nextDash.customer) {
            mergedCustomer = { ...mergedCustomer, ...nextDash.customer };
          }
        } else {
          fetchDashboard();
        }
        setIsAuthenticated(true);
        setCustomer(mergedCustomer);
        setViewState('app');
        writePortalSwrSession(mergedCustomer, nextDash || latestContextRef.current.dashboardData);

        // Sinkronisasi Token FCM dari Android Bridge ke Database Pelanggan
        syncFcmToken(mergedCustomer);

        // Kunci Titik Lokasi Rumah (GPS) otomatis jika belum terkunci dan terhubung ke WiFi rumah
        syncGpsLocation(mergedCustomer);
      } else {
        clearPortalSwrSession();
        setIsAuthenticated(false);
        setViewState('login');
      }
    } catch (e) {
      if (!silent) {
        setIsAuthenticated(false);
        setViewState('login');
      }
    } finally {
      setLoading(false);
    }
  };

  const syncFcmToken = async (targetCustomer) => {
    if (!window.AndroidBridge || typeof window.AndroidBridge.getFcmToken !== 'function') return;
    try {
      const token = window.AndroidBridge.getFcmToken();
      if (token && token.length > 20) {
        const syncKey = targetCustomer?.id_pelanggan
          ? `mytekno_synced_fcm_token_${targetCustomer.id_pelanggan}`
          : 'mytekno_synced_fcm_token';
        const lastSyncedToken = sessionStorage.getItem(syncKey);
        if (lastSyncedToken !== token) {
          const res = await PortalAuthService.registerFcm(
            token,
            targetCustomer?.id_pelanggan,
            targetCustomer?.kantor
          );
          if (res.ok && res.data?.ok) {
            sessionStorage.setItem(syncKey, token);
          }
        }
      }
    } catch (_) {}
  };

  const syncGpsLocation = (targetCustomer) => {
    if (!targetCustomer) return;
    // Syarat Mutlak: Wajib terhubung ke sinyal WiFi rumah pelanggan
    if (!targetCustomer.is_connected_to_home_wifi) return;
    // Cukup sekali: Jika koordinat sudah tersimpan permanen di database, jangan minta lagi
    if (targetCustomer.lokasi_gps && targetCustomer.lokasi_gps.trim() !== '') return;

    const attemptedKey = `mytekno_gps_sync_${targetCustomer.id_pelanggan}`;
    if (sessionStorage.getItem(attemptedKey)) return;

    const performSave = async (lat, lng, acc) => {
      try {
        const res = await PortalProfilService.lockGpsLocation(lat, lng, acc);
        if (res.ok && res.data?.ok) {
          sessionStorage.setItem(attemptedKey, 'true');
          const newLoc = res.data.lokasi_gps;
          setCustomer((prev) => ({ ...(prev || {}), lokasi_gps: newLoc }));
        }
      } catch (err) {
        console.warn('Gagal mengunci lokasi GPS rumah:', err);
      }
    };

    // 1. Coba baca via AndroidBridge Native jika tersedia
    if (window.AndroidBridge && typeof window.AndroidBridge.getCurrentLocation === 'function') {
      try {
        const locStr = window.AndroidBridge.getCurrentLocation();
        if (locStr && typeof locStr === 'string' && locStr.includes(',')) {
          const parts = locStr.split(',');
          const lat = parseFloat(parts[0]);
          const lng = parseFloat(parts[1]);
          if (!isNaN(lat) && !isNaN(lng)) {
            performSave(lat, lng, 10);
            return;
          }
        }
      } catch (_) {}
    }

    // 2. Fallback standar HTML5 Geolocation API (berjalan senyap di latar belakang)
    if (typeof navigator !== 'undefined' && 'geolocation' in navigator) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const lat = pos.coords.latitude;
          const lng = pos.coords.longitude;
          const acc = pos.coords.accuracy;
          performSave(lat, lng, acc);
        },
        (err) => {
          console.warn('Geolocation permission or error:', err.message);
          // Cegah percobaan berulang dalam sesi aktif jika ditolak pengguna
          sessionStorage.setItem(attemptedKey, 'denied');
        },
        {
          enableHighAccuracy: true,
          timeout: 10000,
          maximumAge: 300000
        }
      );
    }
  };

  const portalDashboardQuery = usePortalDashboardQuery({
    enabled: isAuthenticated && viewState === 'app',
    initialData: initialSwr?.dashboardData || undefined,
  });

  useEffect(() => {
    const nextDash = portalDashboardQuery.data;
    if (!nextDash || !nextDash.ok) return;
    setDashboardData(nextDash);
    if (nextDash.customer) {
      setCustomer((prev) => {
        const merged = { ...(prev || {}), ...nextDash.customer };
        writePortalSwrSession(merged, nextDash);
        return merged;
      });
      syncGpsLocation(nextDash.customer);
    }
  }, [portalDashboardQuery.data]);

  const fetchDashboard = async () => {
    if (isFetchingDashboardRef.current) return;
    isFetchingDashboardRef.current = true;
    try {
      await portalDashboardQuery.refetch();
    } catch (e) {
      console.error(e);
    } finally {
      isFetchingDashboardRef.current = false;
    }
  };

  const refreshUnreadStatus = () => {
    if (isRefreshingUnreadRef.current) return;
    const { customer: latestCust, dashboardData: latestDash } = latestContextRef.current;
    const pel = { ...(latestCust || {}), ...(latestDash?.customer || {}) };
    if (!pel || !pel.id_pelanggan) return;
    isRefreshingUnreadRef.current = true;
    Promise.allSettled([
      PortalKendalaService.list(),
      PortalPembayaranService.getRiwayat(5)
    ])
      .then(([ticketRes, paymentRes]) => {
        const tickets = ticketRes.status === 'fulfilled' && ticketRes.value?.ok && ticketRes.value.data?.tickets
          ? ticketRes.value.data.tickets : [];
        const payments = paymentRes.status === 'fulfilled' && paymentRes.value?.ok && paymentRes.value.data?.invoices
          ? paymentRes.value.data.invoices : [];
        const unread = checkHasUnreadNotifications(pel, tickets, payments);
        setHasUnreadNotifications(unread);

        // Pengiriman Notifikasi Adaptif: Android Bridge (in-app/push) & Web Notifications API (Chrome/Windows)
        const notifyCustomer = (title, message, isEmergency = false, tag = undefined, onClick = undefined) => {
          if (window.AndroidBridge && typeof window.AndroidBridge.showNativeNotification === 'function') {
            try {
              window.AndroidBridge.showNativeNotification(title, message, isEmergency);
            } catch (_) {}
          } else {
            showDesktopNotification(title, {
              body: message,
              tag: tag || title,
              icon: '/tekno-indo-logo.png',
              onClick
            });
          }
        };

        // 1. Notifikasi Status Sinyal / Gangguan Jaringan (LOS & Pemulihan Kembali Normal)
        const lastLogConn = dashboardData?.last_log?.status_koneksi?.toUpperCase?.();
        const alertedLosKey = 'mytekno_alerted_los_status';
        const lastAlertedStatus = sessionStorage.getItem(alertedLosKey);

        if (lastLogConn === 'LOS') {
          if (lastAlertedStatus !== 'LOS') {
            sessionStorage.setItem(alertedLosKey, 'LOS');
            notifyCustomer(
              'Pemberitahuan Gangguan Jaringan',
              'Mohon maaf atas ketidaknyamanannya, koneksi internet Anda saat ini terdeteksi mengalami gangguan (LOS). Tim teknisi kami sedang segera menangani kendala ini.',
              true,
              'mytekno-los-alert',
              () => switchTab('beranda')
            );
          }
        } else if (lastLogConn && lastLogConn !== 'LOS') {
          // Jika sebelumnya pernah mengalami LOS dan sekarang sudah kembali pulih/normal
          if (lastAlertedStatus === 'LOS') {
            sessionStorage.setItem(alertedLosKey, 'NORMAL');
            notifyCustomer(
              'Koneksi Internet Telah Pulih',
              'Koneksi internet Anda telah kembali normal dan aktif. Terima kasih atas kesabaran Anda telah menggunakan layanan kami!',
              false,
              'mytekno-recovered-alert',
              () => switchTab('beranda')
            );
          } else if (!lastAlertedStatus) {
            sessionStorage.setItem(alertedLosKey, lastLogConn);
          }
        }

        // 2. Notifikasi jika status tiket pelanggan berubah
        const alertedTicketStorageKey = 'mytekno_alerted_ticket_status';
        let lastTicketStatusMap = {};
        try {
          const rawMap = localStorage.getItem(alertedTicketStorageKey);
          if (rawMap) lastTicketStatusMap = JSON.parse(rawMap);
        } catch (_) {}

        tickets.forEach((t) => {
          const ticketKey = `${t.id_tiket || t.id}:${t.status}`;
          if (t.id_tiket && lastTicketStatusMap[t.id_tiket] !== t.status) {
            lastTicketStatusMap[t.id_tiket] = t.status;
            const labelStatus = t.status === 'SELESAI'
              ? 'Laporan kendala WiFi Anda telah selesai ditangani'
              : t.status === 'DIPROSES'
              ? 'Teknisi kami sedang menuju lokasi untuk perbaikan'
              : `Status laporan Anda: ${t.status}`;

            notifyCustomer(
              `Tiket #${t.id_tiket}`,
              labelStatus,
              false,
              `ticket-${t.id_tiket}-${t.status}`,
              () => switchTab('kendala')
            );
          }
        });

        try {
          localStorage.setItem(alertedTicketStorageKey, JSON.stringify(lastTicketStatusMap));
        } catch (_) {}

        // 3. Notifikasi Native Pengingat Tagihan dari Admin NOC
        // Gunakan localStorage (bukan sessionStorage) & abaikan log lama (> 15 menit)
        // agar pengingat jam 10:00 WIB tidak berulang setiap kali user membuka aplikasi / login ulang.
        const billingAlert = pel.billing_reminder;
        if (billingAlert && billingAlert.id) {
          const alertedBillingKey = `mytekno_alerted_billing_${billingAlert.id}`;
          const alertTs = billingAlert.timestamp_iso ? Date.parse(billingAlert.timestamp_iso) : NaN;
          const isFreshAlert = Number.isFinite(alertTs) && (Date.now() - alertTs) <= 15 * 60 * 1000;
          const alreadyAlerted = (() => {
            try {
              return Boolean(localStorage.getItem(alertedBillingKey));
            } catch (_) {
              return Boolean(sessionStorage.getItem(alertedBillingKey));
            }
          })();
          if (isFreshAlert && !alreadyAlerted) {
            try {
              localStorage.setItem(alertedBillingKey, '1');
            } catch (_) {
              sessionStorage.setItem(alertedBillingKey, '1');
            }
            notifyCustomer(
              'Pengingat Tagihan Internet',
              billingAlert.pesan || 'Tagihan internet bulanan Anda telah terbit. Silakan lakukan pembayaran agar layanan tetap aktif.',
              false,
              alertedBillingKey,
              () => switchTab('pembayaran')
            );
          }
        }
      })
      .catch(() => {
        const unread = checkHasUnreadNotifications(pel, [], []);
        setHasUnreadNotifications(unread);
      })
      .finally(() => {
        isRefreshingUnreadRef.current = false;
      });
  };

  useEffect(() => {
    if (isAuthenticated && customer?.id_pelanggan) {
      const timer = setTimeout(() => {
        refreshUnreadStatus();
      }, 400);
      return () => clearTimeout(timer);
    }
  }, [isAuthenticated, customer?.id_pelanggan]);

  // Listener sinkronisasi perubahan status notifikasi (read / delete)
  useEffect(() => {
    const handleNotifUpdate = () => {
      refreshUnreadStatus();
    };
    window.addEventListener('teknocust_notifications_updated', handleNotifUpdate);
    return () => {
      window.removeEventListener('teknocust_notifications_updated', handleNotifUpdate);
    };
  }, []);

  useEffect(() => {
    fetchSession(Boolean(initialSwrRef.current));
  }, []);

  const handleLoginSuccess = (custData) => {
    setIsAuthenticated(true);
    setCustomer(custData);
    setViewState('app');
    switchTab('beranda', true, { skipDashboardFetch: true });
    fetchDashboard();
    syncFcmToken(custData);
  };

  const handleLogout = async () => {
    let fcmToken = null;
    const platform = typeof window !== 'undefined' && window.AndroidBridge ? 'APP' : 'WEB';
    if (typeof window !== 'undefined' && window.AndroidBridge && typeof window.AndroidBridge.getFcmToken === 'function') {
      try {
        fcmToken = window.AndroidBridge.getFcmToken() || null;
      } catch (_) {}
    }

    // Optimistic UI: langsung keluar ke layar login pada klik pertama tanpa menunggu jaringan
    clearPortalSwrSession();
    queryClient.clear();
    try {
      Object.keys(sessionStorage).forEach((k) => {
        if (k.startsWith('mytekno_synced_fcm_token')) {
          sessionStorage.removeItem(k);
        }
      });
    } catch (_) {}
    setIsAuthenticated(false);
    setCustomer(null);
    setDashboardData(null);
    setViewState('login');
    window.history.pushState({}, '', '/portal');
    setActiveTab('beranda');

    try {
      await PortalAuthService.logout(fcmToken, platform);
    } catch (e) {
      console.error(e);
    }
  };

  if (loading) {
    return (
      <div className="min-h-[100dvh] bg-[#f3f4f6] flex items-center justify-center">
        <PortalSemanticSkeleton tab="app" />
      </div>
    );
  }

  if (['kebijakan-privasi', 'privasi', 'privacy-policy', 'syarat-ketentuan', 'terms'].includes(activeTab)) {
    return (
      <Suspense fallback={<div className="min-h-[100dvh] bg-[#f3f4f6] flex items-center justify-center"><PortalSemanticSkeleton tab="app" /></div>}>
        <PortalLegalPage
          initialTab={activeTab}
          onBack={() => {
            if (isAuthenticated) {
              switchTab('profil');
            } else {
              setViewState('login');
              window.history.pushState({}, '', '/portal');
              setActiveTab('beranda');
            }
          }}
        />
      </Suspense>
    );
  }

  if (viewState === 'reset') {
    return <PortalResetPasswordView onBackToLogin={() => setViewState('login')} />;
  }

  if (!isAuthenticated || viewState === 'login') {
    return (
      <PortalLoginView
        onLoginSuccess={handleLoginSuccess}
        onGoToReset={() => setViewState('reset')}
      />
    );
  }

  const validPortalTabs = ['beranda', 'kendala', 'wifi', 'kuota', 'profil', 'pembayaran', 'notifikasi'];
  if (!validPortalTabs.includes(activeTab)) {
    return (
      <div className="min-h-[100dvh] bg-gradient-to-br from-[#ecfeff] via-[#f0f9ff] to-[#e0f2fe] flex flex-col justify-between p-4 text-slate-900 font-sans antialiased">
        <div className="flex-1 flex items-center justify-center">
          <PortalErrorView
            errorCode={404}
            title="Halaman MyTekno Tidak Ditemukan"
            description={`Menu atau rute "${window.location.pathname}" tidak tersedia pada portal mandiri pelanggan.`}
            primaryActionLabel="Beranda"
            onBackToHome={() => switchTab('beranda')}
          />
        </div>
        <div className="py-4 text-center text-[0.6875rem] text-slate-500 font-mono">
          &copy; 2026 MyTekno - Layanan Mandiri Pelanggan Internet
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 sm:relative sm:min-h-[100dvh] bg-slate-200/90 p-0 sm:p-4 pb-0 sm:pb-4 flex justify-center items-center text-slate-900 font-sans antialiased overflow-hidden overscroll-none select-none">
      {/* Mobile Shell Wrapper (Max 440px dengan latar slate-100 halus agar kartu putih timbul tegas) */}
      <div className="w-full max-w-[440px] mx-auto h-[100dvh] sm:h-[92dvh] bg-[#F1F5F9] relative flex flex-col sm:rounded-2xl sm:shadow-lg sm:shadow-slate-900/5 sm:border sm:border-slate-300/70 overflow-hidden overscroll-none">
        {/* Area Konten Utama Mandiri Seluruh Tab */}
        <div className="flex-1 flex flex-col min-h-0 relative overflow-hidden">
          <Suspense fallback={<PortalSemanticSkeleton tab={activeTab} />}>
            {activeTab === 'beranda' && (
            <PortalDashboardTab
              data={dashboardData}
              hasUnreadNotifications={hasUnreadNotifications}
              onNavigate={(tab) => switchTab(tab)}
              onOpenNotifications={() => switchTab('notifikasi')}
            />
          )}
          {activeTab === 'kendala' && (
            <PortalTicketsTab
              customer={customer}
              dashboardData={dashboardData}
              hasUnreadNotifications={hasUnreadNotifications}
              onOpenNotifications={() => switchTab('notifikasi')}
            />
          )}
          {activeTab === 'wifi' && (
            <PortalWifiTab
              customer={customer}
              dashboardData={dashboardData}
              hasUnreadNotifications={hasUnreadNotifications}
              onNavigate={(tab) => switchTab(tab)}
              onOpenNotifications={() => switchTab('notifikasi')}
            />
          )}
          {activeTab === 'kuota' && (
            <PortalQuotaTab
              customer={customer}
              dashboardData={dashboardData}
              hasUnreadNotifications={hasUnreadNotifications}
              onOpenNotifications={() => switchTab('notifikasi')}
            />
          )}
          {activeTab === 'profil' && (
            <PortalProfileTab
              customer={customer}
              dashboardData={dashboardData}
              hasUnreadNotifications={hasUnreadNotifications}
              onNavigate={(tab) => switchTab(tab)}
              onCustomerUpdate={(updated) => setCustomer((prev) => ({ ...prev, ...updated }))}
              onLogout={handleLogout}
              onOpenNotifications={() => switchTab('notifikasi')}
            />
          )}
          {activeTab === 'pembayaran' && (
            <PortalPaymentTab
              customer={customer}
              dashboardData={dashboardData}
              hasUnreadNotifications={hasUnreadNotifications}
              initialSubTab={paymentSubTab}
              onBack={() => switchTab('beranda')}
              onOpenNotifications={() => switchTab('notifikasi')}
            />
          )}
          {activeTab === 'notifikasi' && (
            <PortalNotificationsPage
              customer={customer}
              dashboardData={dashboardData}
              onBack={() => switchTab('beranda')}
              onNavigate={(tab, subTab) => {
                if (subTab) setPaymentSubTab(subTab);
                switchTab(tab);
              }}
            />
          )}
          </Suspense>
        </div>

        

        {/* Bottom Navigation Bar di Dalam Shell */}
        <PortalBottomNav activeTab={activeTab} onTabChange={(tab) => switchTab(tab)} />
      </div>
    </div>
  );
}

export default PortalCustomerApp;
