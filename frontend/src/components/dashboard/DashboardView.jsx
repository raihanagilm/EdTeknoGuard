import React, { useState, useEffect, useRef, useCallback, useMemo } from 'react'
import { MonitoringService } from '../../services/api'
import { ConfirmDialogModal } from '../common/ConfirmDialogModal'
import { ToastNotification } from '../common/ToastNotification'
import { DashboardControlBar } from './DashboardControlBar'
import { DashboardQuickShortcuts } from './DashboardQuickShortcuts'
import { DashboardChartSection } from './DashboardChartSection'
import { queryClient } from '../../lib/queryClient'
import {
  monitoringKeys,
  useMonitoringStatusQuery,
  useMonitoringKpiQuery,
  useAvailableDatesQuery,
  useUnreadTicketsCount
} from '../../hooks/useMonitoringQueries'

const DEFAULT_SCAN_PROGRESS = {
  current: 0,
  total: 0,
  percent: 0,
  is_scanning: false,
  is_paused: false,
  elapsed_seconds: 0,
  estimated_total_seconds: 0,
  last_scan_duration: 0,
  target_kantor: 'all'
}

const DEFAULT_KPI = {
  total_monitored: 0,
  normal: 0,
  warning: 0,
  critical: 0,
  los: 0,
  monitored_inactive: 0,
  warning_threshold: -26.0,
  critical_threshold: -27.0
}

const EMPTY_DATES = []
const EMPTY_MISSING_FIELDS = []

export function DashboardView({
  activeOffice = 'all',
  currentUser = { role: 'super admin', name: 'Admin NOC' },
  kantorList = [],
  onNavigate = () => {}
}) {
  // Helper mendapatkan label nama kantor dinamis dari kantorList
  const getOfficeDisplayName = useCallback((code) => {
    if (!code || code === 'all') return 'Seluruh Kantor'
    const found = kantorList.find((k) => k.kode === code)
    if (found && found.nama) {
      return found.nama.replace(/^Kantor\s+/i, '').trim()
    }
    return code.charAt(0).toUpperCase() + code.slice(1)
  }, [kantorList])

  const [isStartingScan, setIsStartingScan] = useState(() => {
    try {
      const saved = sessionStorage.getItem('tekno_active_scan_initiating')
      if (saved) {
        const parsed = JSON.parse(saved)
        if (Date.now() - parsed.startTime < 15000) return true
      }
    } catch (_) {}
    return false
  })
  const [scanActionType, setScanActionType] = useState(null) // null | 'pause' | 'resume' | 'stop'
  const [isStopModalOpen, setIsStopModalOpen] = useState(false)
  const [isToggling, setIsToggling] = useState(false)
  const [actionNetworkError, setActionNetworkError] = useState(false)
  const [configOverride, setConfigOverride] = useState(null)

  // Mutex lock untuk mencegah double-click mikro saat request in-flight
  const actionInProgressRef = useRef(false)

  // React Query: Status, KPI, Available Dates, & Unread Tickets
  const {
    data: statusData,
    isError: isStatusError,
    refetch: refetchStatus
  } = useMonitoringStatusQuery(activeOffice, { enabled: true, fastScan: isStartingScan })

  const {
    data: kpiData,
    refetch: refetchKpi
  } = useMonitoringKpiQuery(activeOffice, { enabled: true })

  const {
    data: availableDatesData
  } = useAvailableDatesQuery(activeOffice, { enabled: true })

  const unreadTicketsCount = useUnreadTicketsCount(activeOffice, { enabled: true })

  const engineStatus = statusData?.scheduler_status || 'RUNNING'
  const isOfficeActive = statusData?.is_office_active !== undefined ? statusData.is_office_active : true
  const isConfigured = configOverride ? configOverride.isConfigured : (statusData?.is_configured !== undefined ? statusData.is_configured : true)
  const configError = configOverride ? configOverride.configError : (statusData?.config_error || null)
  const lastScanTime = statusData?.last_scan_time || '-'
  const nextRunTime = statusData?.next_run_time || '-'
  const intervalMinutes = statusData?.interval_minutes || 10
  const isScanning = Boolean(statusData?.is_scanning)
  const isNetworkError = actionNetworkError || isStatusError

  const scanProgress = useMemo(() => {
    const sp = statusData?.scan_progress
    if (!sp) return DEFAULT_SCAN_PROGRESS
    return {
      current: sp.current || 0,
      total: sp.total || 0,
      percent: sp.percent || 0,
      is_scanning: sp.is_scanning || false,
      is_paused: sp.is_paused || false,
      elapsed_seconds: sp.elapsed_seconds || 0,
      estimated_total_seconds: sp.estimated_total_seconds || 0,
      last_scan_duration: sp.last_scan_duration || 0,
      target_kantor: sp.target_kantor || 'all'
    }
  }, [statusData?.scan_progress])

  const kpi = kpiData || DEFAULT_KPI
  const availableDates = availableDatesData ?? EMPTY_DATES

  useEffect(() => {
    setConfigOverride(null)
    setActionNetworkError(false)
  }, [activeOffice])

  useEffect(() => {
    if (isScanning) {
      setIsStartingScan(false)
      try {
        sessionStorage.removeItem('tekno_active_scan_initiating')
      } catch (_) {}
      return
    }
    try {
      const saved = sessionStorage.getItem('tekno_active_scan_initiating')
      if (saved) {
        const parsed = JSON.parse(saved)
        if (Date.now() - parsed.startTime > 8000) {
          sessionStorage.removeItem('tekno_active_scan_initiating')
          setIsStartingScan(false)
        }
      } else {
        setIsStartingScan(false)
      }
    } catch (_) {
      setIsStartingScan(false)
    }
  }, [isScanning, statusData])

  // Toast State
  const [toast, setToast] = useState({
    show: false,
    message: '',
    type: 'info'
  })

  const showToast = useCallback((message, type = 'info') => {
    setToast({ show: true, message, type })
  }, [])

  // Aksi-aksi Pemindaian & Kontrol
  const handleStartScan = useCallback(async () => {
    if (actionInProgressRef.current || isScanning || isStartingScan) return
    const targetLabel = activeOffice && activeOffice !== 'all' ? getOfficeDisplayName(activeOffice) : 'Seluruh Kantor'

    if (!isConfigured) {
      const errDetail = configError || 'Pengaturan sistem kantor belum disetel di database. Buka menu Pengaturan untuk menyimpan.'
      showToast(errDetail, 'error')
      return
    }

    actionInProgressRef.current = true
    setIsStartingScan(true)
    queryClient.setQueryData(monitoringKeys.status(activeOffice), (prev) => ({
      ...(prev || {}),
      is_scanning: true
    }))
    try {
      sessionStorage.setItem('tekno_active_scan_initiating', JSON.stringify({
        kantor: activeOffice,
        startTime: Date.now()
      }))
    } catch (_) {}
    showToast(`Memulai pemindaian manual ONT ${targetLabel}...`, 'info')

    try {
      const res = await MonitoringService.triggerScanAll({ kantor: activeOffice })
      if (res.ok && res.data && res.data.status !== 'error') {
        setActionNetworkError(false)
        showToast(res.data?.message || `Pemindaian ONT ${targetLabel} berhasil dimulai!`, 'success')
        await Promise.all([refetchStatus(), refetchKpi()])
      } else {
        const errMsg = res.data?.message || 'Pemindaian gagal dimulai'
        showToast(errMsg, res.data?.error_type === 'CONFIG_MISSING' ? 'error' : 'info')
        if (res.data?.error_type === 'CONFIG_MISSING') {
          setConfigOverride({ isConfigured: false, configError: res.data?.message })
        }
      }
    } catch (err) {
      console.error('Gagal memicu pemindaian:', err)
      showToast('Koneksi Gagal: Tidak dapat menghubungi modem ONT (10.10.x.x)', 'error')
      setActionNetworkError(true)
    } finally {
      actionInProgressRef.current = false
      const saved = sessionStorage.getItem('tekno_active_scan_initiating')
      if (!saved) {
        setIsStartingScan(false)
      }
      refetchStatus()
      refetchKpi()
    }
  }, [activeOffice, isScanning, isStartingScan, isConfigured, configError, getOfficeDisplayName, showToast, refetchStatus, refetchKpi])

  const handlePauseScan = useCallback(async () => {
    if (actionInProgressRef.current || scanActionType) return
    actionInProgressRef.current = true
    setScanActionType('pause')

    try {
      const res = await MonitoringService.pauseScan({ kantor: activeOffice })
      if (res.ok && res.data?.status !== 'error') {
        showToast('Pemindaian dijeda. Progres tersimpan ke sistem.', 'info')
        await refetchStatus()
      } else {
        showToast(res.data?.message || 'Gagal menjeda pemindaian', 'error')
      }
    } catch (err) {
      showToast('Gagal menjeda pemindaian', 'error')
    } finally {
      actionInProgressRef.current = false
      setScanActionType(null)
    }
  }, [activeOffice, scanActionType, showToast, refetchStatus])

  const handleResumeScan = useCallback(async () => {
    if (actionInProgressRef.current || scanActionType) return
    actionInProgressRef.current = true
    setScanActionType('resume')

    try {
      const res = await MonitoringService.resumeScan({ kantor: activeOffice })
      if (res.ok && res.data?.status !== 'error') {
        showToast('Melanjutkan pemindaian ONT dari posisi jeda...', 'success')
        queryClient.setQueryData(monitoringKeys.status(activeOffice), (prev) => ({
          ...(prev || {}),
          is_scanning: true
        }))
        await refetchStatus()
      } else {
        showToast(res.data?.message || 'Gagal melanjutkan pemindaian', 'error')
      }
    } catch (err) {
      showToast('Gagal melanjutkan pemindaian', 'error')
    } finally {
      actionInProgressRef.current = false
      setScanActionType(null)
    }
  }, [activeOffice, scanActionType, showToast, refetchStatus])

  const handleOpenStopModal = useCallback(() => {
    if (actionInProgressRef.current || scanActionType) return
    setIsStopModalOpen(true)
  }, [scanActionType])

  const handleConfirmStopScan = useCallback(async () => {
    if (actionInProgressRef.current) return
    actionInProgressRef.current = true
    setScanActionType('stop')

    try {
      const res = await MonitoringService.stopScan({ kantor: activeOffice })
      if (res.ok && res.data?.status !== 'error') {
        showToast('Pemindaian dihentikan paksa. Data progres dibersihkan.', 'info')
        queryClient.setQueryData(monitoringKeys.status(activeOffice), (prev) => ({
          ...(prev || {}),
          is_scanning: false
        }))
        await Promise.all([refetchStatus(), refetchKpi()])
      } else {
        showToast(res.data?.message || 'Gagal menghentikan pemindaian', 'error')
      }
    } catch (err) {
      showToast('Gagal menghentikan pemindaian', 'error')
    } finally {
      actionInProgressRef.current = false
      setScanActionType(null)
      setIsStopModalOpen(false)
    }
  }, [activeOffice, showToast, refetchStatus, refetchKpi])

  const handleToggleScheduler = useCallback(async () => {
    if (actionInProgressRef.current || isToggling) return
    actionInProgressRef.current = true
    setIsToggling(true)

    const nextStatus = engineStatus === 'RUNNING' ? 'STOPPED' : 'RUNNING'
    try {
      const res = await MonitoringService.toggleScheduler({ kantor: activeOffice })
      if (res.ok) {
        queryClient.setQueryData(monitoringKeys.status(activeOffice), (prev) => ({
          ...(prev || {}),
          scheduler_status: nextStatus
        }))
        showToast(
          nextStatus === 'RUNNING'
            ? 'Jadwal pemindaian otomatis diaktifkan'
            : 'Jadwal pemindaian otomatis dijeda',
          'success'
        )
        await refetchStatus()
      } else {
        showToast(res.data?.message || 'Gagal mengubah status jadwal', 'error')
      }
    } catch (err) {
      showToast('Koneksi Gagal: Tidak dapat menghubungi server', 'error')
    } finally {
      actionInProgressRef.current = false
      setIsToggling(false)
    }
  }, [activeOffice, engineStatus, isToggling, showToast, refetchStatus])

  // Hak Akses
  const isSuperAdmin = currentUser?.role === 'super admin'
  const isAdminOrSuper = isSuperAdmin || currentUser?.role === 'admin'
  const isAnyActionLoading = isStartingScan || scanActionType !== null || isToggling
  const scanTargetKantor = (scanProgress?.target_kantor || 'all').toLowerCase()
  const currentOfficeLower = (activeOffice || 'all').toLowerCase()
  const isCurrentOfficeScan = scanTargetKantor === 'all' || scanTargetKantor === currentOfficeLower
  const [activeMetric, setActiveMetric] = useState('total')

  const canControlCurrentScan = isSuperAdmin || (currentUser?.role === 'admin' && scanTargetKantor === currentOfficeLower)

  return (
    <div className="space-y-5 font-sans">
      {/* 1. KARTU BENTO TERPADU: STATUS PEMANTAUAN + 6 METRIK */}
      <DashboardControlBar
        activeOffice={activeOffice}
        getOfficeDisplayName={getOfficeDisplayName}
        engineStatus={engineStatus}
        isOfficeActive={isOfficeActive}
        isConfigured={isConfigured}
        configError={configError}
        isNetworkError={isNetworkError}
        intervalMinutes={intervalMinutes}
        lastScanTime={lastScanTime}
        nextRunTime={nextRunTime}
        isScanning={isScanning}
        isStartingScan={isStartingScan}
        scanActionType={scanActionType}
        isToggling={isToggling}
        scanProgress={scanProgress}
        isCurrentOfficeScan={isCurrentOfficeScan}
        canControlCurrentScan={canControlCurrentScan}
        isAdminOrSuper={isAdminOrSuper}
        isSuperAdmin={isSuperAdmin}
        isAnyActionLoading={isAnyActionLoading}
        handleStartScan={handleStartScan}
        handleToggleScheduler={handleToggleScheduler}
        handlePauseScan={handlePauseScan}
        handleResumeScan={handleResumeScan}
        handleOpenStopModal={handleOpenStopModal}
        kpi={kpi}
        activeMetric={activeMetric}
        setActiveMetric={setActiveMetric}
        onNavigate={onNavigate}
      />

      {/* 2. MENU LAYANAN & OPERASIONAL (MOBILE ONLY QUICK TILES) */}
      <DashboardQuickShortcuts
        currentUser={currentUser}
        isSuperAdmin={isSuperAdmin}
        unreadTicketsCount={unreadTicketsCount}
        onNavigate={onNavigate}
      />

      {/* 3. VISUALISASI GRAFIK RIWAYAT REDAMAN (CHART.JS) */}
      <DashboardChartSection
        activeOffice={activeOffice}
        kpi={kpi}
        isScanning={isScanning}
        lastScanTime={lastScanTime}
        availableDates={availableDates}
      />

      {/* 4. TOAST NOTIFICATION FLOATING */}
      <ToastNotification
        show={toast.show}
        type={toast.type}
        message={toast.message}
        onClose={() => setToast((prev) => ({ ...prev, show: false }))}
      />

      {/* 7. MODAL KONFIRMASI (Hentikan Pemindaian) */}
      <ConfirmDialogModal
        isOpen={isStopModalOpen}
        onClose={() => {
          if (scanActionType !== 'stop') setIsStopModalOpen(false)
        }}
        onConfirm={handleConfirmStopScan}
        title="Hentikan Paksa Pemindaian?"
        message={
          <div className="space-y-1.5">
            <p>
              Apakah Anda yakin ingin menghentikan pemindaian ONT di wilayah{' '}
              <strong className="text-slate-900">{getOfficeDisplayName(activeOffice)}</strong>?
            </p>
            <p className="text-rose-700 font-semibold text-xs">
              Seluruh antrean pemindaian saat ini akan dibatalkan dan progres akan direset ke awal.
            </p>
          </div>
        }
        confirmText="Ya, Hentikan Pemindaian"
        cancelText="Batal"
        variant="danger"
        isLoading={scanActionType === 'stop'}
        loadingText="Menghentikan..."
      />
    </div>
  )
}
