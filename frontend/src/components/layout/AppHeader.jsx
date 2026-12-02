import React, { useState, useEffect, useRef, useCallback } from 'react'
import {
  Bell,
  Building2,
  MoreVertical,
  LogOut,
  RefreshCw
} from 'lucide-react'
import { NotificationsView } from '../notifications/NotificationsView'
import { queryClient } from '../../lib/queryClient'
import {
  monitoringKeys,
  useNotificationsPollQuery,
  useMonitoringStatusQuery
} from '../../hooks/useMonitoringQueries'
import { showDesktopNotification } from '../../utils/webNotification'

const EMPTY_NOTIFS = []

export const AppHeader = React.memo(function AppHeader({
  activeTab,
  activeOffice,
  currentUser,
  onNotificationNavigate,
  kantorList,
  handleSwitchOffice,
  handleLogout
}) {
  const [isNotificationOpen, setIsNotificationOpen] = useState(false)
  const [headerMenuOpen, setHeaderMenuOpen] = useState(false)
  const headerMenuRef = useRef(null)

  const { data: notifData, isLoading: notificationLoading } = useNotificationsPollQuery(activeOffice, { enabled: true })
  const { data: statusData } = useMonitoringStatusQuery(activeOffice, { enabled: true })

  const notificationList = notifData?.notifications ?? EMPTY_NOTIFS
  const totalUnreadNotifications = notifData?.totalUnread ?? 0
  const isLiveScanning = Boolean(statusData?.is_scanning)
  const liveScanProgress = statusData?.scan_progress?.percent || 0

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (headerMenuRef.current && !headerMenuRef.current.contains(event.target)) {
        setHeaderMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  const isEmergencyNotif = (item) =>
    item.level === 'critical' ||
    item.level === 'los' ||
    item.is_critical ||
    item.status_koneksi === 'LOS' ||
    item.status_koneksi === 'CRITICAL' ||
    item.id?.startsWith('batch_los') ||
    item.id?.startsWith('batch_critical')

  const removeNotifFromCache = useCallback((item) => {
    queryClient.setQueryData(monitoringKeys.notifications(activeOffice), (prev) => {
      if (!prev) return prev
      const nextList = (prev.notifications || []).filter((n) => n.id !== item.id)
      const isTicket = item.type === 'ticket' || item.target_tab === 'tiket'
      return {
        notifications: nextList,
        totalUnread: Math.max(0, (prev.totalUnread || 0) - 1),
        unreadTickets: isTicket ? Math.max(0, (prev.unreadTickets || 0) - 1) : (prev.unreadTickets || 0)
      }
    })
  }, [activeOffice])

  const handleNotificationItemClick = useCallback(async (item) => {
    setIsNotificationOpen(false)
    const targetKantor = (item.target_kantor || item.kantor || '').trim().toLowerCase()

    if (!isEmergencyNotif(item)) {
      try {
        await fetch('/api/notifications/read', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            type: item.type,
            reference_id: item.reference_id || item.id,
            kantor: targetKantor || activeOffice
          })
        })
        removeNotifFromCache(item)
      } catch (e) {
        console.warn('Failed to mark notification read:', e)
      }
    }

    if (typeof onNotificationNavigate === 'function') {
      onNotificationNavigate(item)
    }
  }, [activeOffice, onNotificationNavigate, removeNotifFromCache])

  const handleDismissNotificationItem = useCallback(async (item) => {
    if (isEmergencyNotif(item)) return
    try {
      await fetch('/api/notifications/read', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          type: item.type,
          reference_id: item.reference_id || item.id,
          kantor: item.kantor || activeOffice
        })
      })
      removeNotifFromCache(item)
    } catch (e) {
      console.warn('Failed to dismiss notification item:', e)
    }
  }, [activeOffice, removeNotifFromCache])

  const handleMarkAllNotificationsRead = useCallback(async () => {
    try {
      if (notificationList.length === 0) return
      await fetch('/api/notifications/read-all', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          items: notificationList.map((n) => ({
            type: n.type,
            reference_id: n.reference_id || n.id,
            kantor: n.kantor || activeOffice
          }))
        })
      })
      queryClient.setQueryData(monitoringKeys.notifications(activeOffice), {
        notifications: [],
        totalUnread: 0,
        unreadTickets: 0
      })
    } catch (e) {
      console.warn('Failed to mark all notifications read:', e)
    }
  }, [activeOffice, notificationList])

  // Web Notifications API (Desktop Chrome/Edge) dengan matriks hak akses Role & Kantor
  useEffect(() => {
    if (!Array.isArray(notificationList) || notificationList.length === 0) return
    try {
      const alertedKey = 'edtekno_alerted_desktop_notifs'
      let alertedSet = new Set()
      try {
        const saved = sessionStorage.getItem(alertedKey)
        if (saved) alertedSet = new Set(JSON.parse(saved))
      } catch (_) {}

      const userRole = (currentUser?.role || 'teknisi').toLowerCase()
      const userAllowed = Array.isArray(currentUser?.allowed_kantor)
        ? currentUser.allowed_kantor.map((k) => String(k).toLowerCase())
        : []
      const isSuperAdmin = userRole === 'super admin' || currentUser?.username === 'admin'

      notificationList.forEach((item) => {
        const itemKantor = (item.kantor || '').toLowerCase()
        if (!isSuperAdmin && itemKantor && itemKantor !== 'all' && userAllowed.length > 0) {
          if (!userAllowed.includes(itemKantor)) {
            return
          }
        }

        const isCriticalOptik = item.is_critical || item.level === 'los' || item.level === 'critical'
        const isTicket = item.type === 'ticket' || item.target_tab === 'tiket'
        const isCredential = item.level === 'invalid' || item.target_status === 'INVALID' || item.type === 'invalid_cred'
        const isBilling = item.type === 'billing' || item.target_tab === 'pembayaran'
        const isSystem = item.type === 'system' || item.type === 'config_missing'

        let shouldShowDesktop = false
        if (isSuperAdmin) {
          shouldShowDesktop = isCriticalOptik || isTicket || isCredential || isBilling || isSystem
        } else if (userRole === 'admin') {
          shouldShowDesktop = isTicket || isCredential || isBilling
        } else if (userRole === 'teknisi') {
          shouldShowDesktop = isTicket || isCriticalOptik
        }

        if (shouldShowDesktop && item.id && !alertedSet.has(item.id)) {
          alertedSet.add(item.id)
          showDesktopNotification(item.title, {
            body: item.message,
            tag: item.id,
            icon: '/tekno-indo-logo.png',
            onClick: () => {
              handleNotificationItemClick(item)
            }
          })
        }
      })

      sessionStorage.setItem(alertedKey, JSON.stringify(Array.from(alertedSet)))
    } catch (notifErr) {
      console.warn('[DesktopNotif] Error triggering desktop notification:', notifErr)
    }
  }, [notificationList, currentUser?.role, currentUser?.username, currentUser?.allowed_kantor, handleNotificationItemClick])
  const tabTitles = {
    beranda: 'Beranda Pemantauan',
    riwayat: 'Riwayat Redaman',
    kuota: 'Pemantauan Kuota',
    pelanggan: 'Data Pelanggan',
    pembayaran: 'Status Tagihan & Bayar',
    tiket: 'Tiket Keluhan',
    log: 'Log Aktivitas',
    'manajemen-kantor': 'Manajemen Kantor & Akun',
    pengguna: 'Manajemen Pengguna',
    kantor: 'Manajemen Kantor',
    pengaturan: 'Pengaturan Sistem'
  }

  // Hitung kantor yang diizinkan untuk user aktif
  let allowedCodes = []
  if (currentUser?.role === 'super admin') {
    allowedCodes = kantorList.map((k) => k.kode)
  } else if (Array.isArray(currentUser?.allowed_kantor)) {
    allowedCodes = currentUser.allowed_kantor
  } else if (typeof currentUser?.allowed_kantor === 'string') {
    try {
      const parsed = JSON.parse(currentUser.allowed_kantor)
      allowedCodes = Array.isArray(parsed) ? parsed : [currentUser.allowed_kantor]
    } catch {
      allowedCodes = currentUser.allowed_kantor.split(',').map((s) => s.trim()).filter(Boolean)
    }
  }

  const normalizedAllowed = allowedCodes.map((c) => String(c || '').trim().toLowerCase()).filter(Boolean)
  const visibleKantors = kantorList.filter(
    (k) => currentUser?.role === 'super admin' || normalizedAllowed.includes(String(k.kode || '').trim().toLowerCase())
  )

  const cleanOfficeName = (name, code) => {
    if (!name) return code ? code.toUpperCase() : 'Kantor'
    return name.replace(/^Kantor\s+/i, '').trim()
  }

  return (
    <header className="h-14 bg-white border-b border-[#CCDDF0] sticky top-0 z-40 px-3 sm:px-7 flex items-center justify-between shadow-2xs">
      <div className="flex items-center gap-2 sm:gap-3 min-w-0">
        <span className="text-xs font-mono font-bold text-[#0B2545] uppercase tracking-wider truncate">
          {tabTitles[activeTab] || `Modul ${activeTab}`}
        </span>
        {isLiveScanning && (
          <div className="flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-cyan-50 border border-cyan-200 text-cyan-800 text-[11px] font-mono font-bold animate-pulse">
            <RefreshCw className="w-3 h-3 animate-spin text-cyan-600 shrink-0" />
            <span className="hidden sm:inline">Memindai ONT</span>
            {liveScanProgress > 0 && <span>({liveScanProgress}%)</span>}
          </div>
        )}
      </div>

      <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
        {/* Ikon Lonceng Notifikasi */}
        <div className="relative">
          <button
            id="btn-bell-notification"
            type="button"
            onClick={() => setIsNotificationOpen((prev) => !prev)}
            className={`relative p-1.5 sm:p-2 rounded-lg border transition cursor-pointer flex items-center justify-center ${
              isNotificationOpen
                ? 'bg-[#026AA7] text-white border-[#035388] shadow-sm'
                : 'bg-[#F1F6FC] hover:bg-[#E2EDF8] text-[#026AA7] border-[#CCDDF0]'
            }`}
            title="Pusat Notifikasi Pemantauan & Tiket"
            aria-label="Pusat Notifikasi Pemantauan & Tiket"
          >
            <Bell className={`w-4 h-4 transition-colors ${isNotificationOpen ? 'text-white' : 'text-[#026AA7]'}`} />
            {totalUnreadNotifications > 0 && (
              <span className={`absolute -top-1.5 -right-1.5 min-w-[17px] h-[17px] bg-rose-500 text-white rounded-full text-[9px] font-mono font-bold flex items-center justify-center px-1 tabular-nums ring-2 shadow-xs transition-all ${
                isNotificationOpen ? 'ring-[#026AA7]' : 'ring-white'
              }`}>
                {totalUnreadNotifications}
              </span>
            )}
          </button>

          <NotificationsView
            isOpen={isNotificationOpen}
            onClose={() => setIsNotificationOpen(false)}
            notifications={notificationList}
            unreadCount={totalUnreadNotifications}
            activeOffice={activeOffice}
            currentUser={currentUser}
            onItemClick={handleNotificationItemClick}
            onDismissItem={handleDismissNotificationItem}
            onMarkAllRead={handleMarkAllNotificationsRead}
            loading={notificationLoading}
          />
        </div>

        {/* Office Switcher Dropdown */}
        <div className="flex items-center gap-1.5 sm:gap-2 px-2 sm:px-3 py-1 sm:py-1.5 rounded-lg border border-[#CCDDF0] bg-[#F1F6FC] text-xs">
          <Building2 className="w-3.5 h-3.5 text-[#026AA7] shrink-0" />
          <span className="text-[11px] font-mono font-semibold text-[#3B5B78] uppercase hidden md:inline">Kantor:</span>
          <select
            value={activeOffice}
            onChange={(e) => handleSwitchOffice(e.target.value)}
            className="bg-transparent text-[#0B2545] font-bold focus:outline-none cursor-pointer pr-1 text-xs"
            title="Pilih Wilayah Kantor Operasional"
          >
            {visibleKantors.length > 0 ? (
              visibleKantors.map((k) => (
                <option key={k.kode} value={k.kode}>
                  {cleanOfficeName(k.nama, k.kode)}
                </option>
              ))
            ) : (
              <option value={activeOffice}>{activeOffice.toUpperCase()}</option>
            )}
          </select>
        </div>

        {/* Tombol Titik Tiga (More Menu & Logout Dropdown) */}
        <div className="relative" ref={headerMenuRef}>
          <button
            type="button"
            onClick={() => setHeaderMenuOpen(!headerMenuOpen)}
            className="p-1.5 sm:p-2 rounded-lg bg-[#F1F6FC] hover:bg-[#E2EDF8] text-[#3B5B78] hover:text-[#0B2545] border border-[#CCDDF0] transition cursor-pointer flex items-center justify-center"
            title="Menu Akun & Sesi"
            aria-label="Menu Akun dan Sesi"
          >
            <MoreVertical className="w-4 h-4" />
          </button>

          {headerMenuOpen && (
            <div className="absolute right-0 mt-2 w-56 bg-white rounded-xl border border-[#CCDDF0] shadow-xl p-2 space-y-1 z-50 animate-in fade-in zoom-in-95 duration-150">
              <div className="p-2.5 bg-[#F1F6FC] rounded-lg border border-[#CCDDF0] mb-1">
                <span className="block text-xs font-semibold text-[#0B2545] truncate">
                  {currentUser?.nama_lengkap || 'Administrator'}
                </span>
                <div className="flex items-center justify-between mt-0.5">
                  <span className="text-[10px] text-[#64839E] font-mono">@{currentUser?.username || 'user'}</span>
                  <span className="text-[9px] uppercase font-bold text-[#026AA7] bg-[#E0F0FF] px-1.5 py-0.5 rounded">
                    {currentUser?.role || 'user'}
                  </span>
                </div>
              </div>

              <button
                type="button"
                onClick={() => {
                  setHeaderMenuOpen(false)
                  handleLogout()
                }}
                className="w-full text-left px-3 py-2 rounded-lg text-xs font-semibold text-rose-700 bg-rose-50/60 hover:bg-rose-100 hover:text-rose-800 flex items-center gap-2 transition cursor-pointer"
              >
                <LogOut className="w-4 h-4 text-rose-600" />
                <span>Keluar Akun (Logout)</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  )
})

