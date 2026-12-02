import { useQuery } from '@tanstack/react-query'
import { MonitoringService } from '../services/api'
import { readSwrCache, writeSwrCache } from '../lib/queryClient'

const NOC_SWR_PREFIX = 'edtekno_swr_'
const DASH_SWR_PREFIX = 'edtekno_dash_swr_'

export const monitoringKeys = {
  status: (office) => ['monitoring', 'status', office || 'all'],
  kpi: (office) => ['monitoring', 'kpi', office || 'all'],
  availableDates: (office) => ['monitoring', 'available-dates', office || 'all'],
  notifications: (office) => ['notifications', 'poll', office || 'all'],
  kantors: () => ['kantor', 'list'],
}

export function useMonitoringStatusQuery(office, { enabled = true, fastScan = false } = {}) {
  const cleanOffice = office || 'all'
  return useQuery({
    queryKey: monitoringKeys.status(cleanOffice),
    enabled,
    queryFn: async () => {
      const res = await MonitoringService.getStatus({ kantor: cleanOffice })
      if (!res?.ok || !res?.data) {
        throw new Error(`HTTP ${res?.status || 500}`)
      }
      writeSwrCache(DASH_SWR_PREFIX, `status_${cleanOffice}`, res.data)
      return res.data
    },
    initialData: () => readSwrCache(DASH_SWR_PREFIX, `status_${cleanOffice}`, 300_000) || undefined,
    initialDataUpdatedAt: () => 0,
    staleTime: 2500,
    refetchInterval: (query) => ((fastScan || query.state.data?.is_scanning) ? 3000 : 20000),
    refetchIntervalInBackground: false,
  })
}

export function useMonitoringKpiQuery(office, { enabled = true } = {}) {
  const cleanOffice = office || 'all'
  return useQuery({
    queryKey: monitoringKeys.kpi(cleanOffice),
    enabled,
    queryFn: async () => {
      const res = await MonitoringService.getKpi({ kantor: cleanOffice })
      if (!res?.ok || !res?.data) {
        throw new Error(`HTTP ${res?.status || 500}`)
      }
      writeSwrCache(DASH_SWR_PREFIX, `kpi_${cleanOffice}`, res.data)
      return res.data
    },
    initialData: () => readSwrCache(DASH_SWR_PREFIX, `kpi_${cleanOffice}`, 300_000) || undefined,
    initialDataUpdatedAt: () => 0,
    staleTime: 10_000,
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
  })
}

export function useAvailableDatesQuery(office, { enabled = true } = {}) {
  const cleanOffice = office || 'all'
  return useQuery({
    queryKey: monitoringKeys.availableDates(cleanOffice),
    enabled,
    queryFn: async () => {
      const res = await MonitoringService.getAvailableDates({ kantor: cleanOffice })
      if (!res?.ok || !res?.data) {
        throw new Error(`HTTP ${res?.status || 500}`)
      }
      const dates = res.data.available_dates || res.data.dates || []
      writeSwrCache(DASH_SWR_PREFIX, `dates_${cleanOffice}`, dates)
      return dates
    },
    initialData: () => {
      const cached = readSwrCache(DASH_SWR_PREFIX, `dates_${cleanOffice}`, 300_000)
      return Array.isArray(cached) ? cached : undefined
    },
    initialDataUpdatedAt: () => 0,
    staleTime: 5 * 60_000,
    refetchOnWindowFocus: false,
  })
}

function normalizeNotificationsPayload(notifRes) {
  const notifications = Array.isArray(notifRes?.notifications) ? notifRes.notifications : []
  const unreadTickets = typeof notifRes?.unread_tickets_count === 'number'
    ? notifRes.unread_tickets_count
    : notifications.filter((n) => n.type === 'ticket' || n.target_tab === 'tiket').length
  const totalUnread = typeof notifRes?.total_unread === 'number'
    ? notifRes.total_unread
    : notifications.length
  return {
    notifications,
    totalUnread,
    unreadTickets,
  }
}

export function useNotificationsPollQuery(office, { enabled = true, select } = {}) {
  const cleanOffice = office || 'all'
  return useQuery({
    queryKey: monitoringKeys.notifications(cleanOffice),
    enabled,
    queryFn: async () => {
      const encodedOffice = encodeURIComponent(cleanOffice)
      const q = cleanOffice && cleanOffice !== 'all' ? `?kantor=${encodedOffice}&_t=${Date.now()}` : `?_t=${Date.now()}`
      const res = await fetch(`/api/notifications/poll${q}`, {
        cache: 'no-store',
        credentials: 'include',
        headers: { 'Cache-Control': 'no-cache', 'Pragma': 'no-cache' },
      })
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`)
      }
      const data = await res.json()
      const normalized = normalizeNotificationsPayload(data)
      writeSwrCache(NOC_SWR_PREFIX, `notifs_${cleanOffice}`, {
        unreadTickets: normalized.unreadTickets,
        totalUnreadNotifications: normalized.totalUnread,
        notificationList: normalized.notifications,
      })
      return normalized
    },
    initialData: () => {
      const cached = readSwrCache(NOC_SWR_PREFIX, `notifs_${cleanOffice}`, 300_000)
      if (!cached) return undefined
      return {
        notifications: Array.isArray(cached.notificationList) ? cached.notificationList : [],
        totalUnread: typeof cached.totalUnreadNotifications === 'number' ? cached.totalUnreadNotifications : 0,
        unreadTickets: typeof cached.unreadTickets === 'number' ? cached.unreadTickets : 0,
      }
    },
    initialDataUpdatedAt: () => 0,
    staleTime: 10_000,
    refetchInterval: 20_000,
    refetchIntervalInBackground: false,
    select,
  })
}

export function useUnreadTicketsCount(office, { enabled = true } = {}) {
  const { data } = useNotificationsPollQuery(office, {
    enabled,
    select: (d) => d?.unreadTickets ?? 0,
  })
  return data ?? 0
}

export function useKantorsQuery({ enabled = true } = {}) {
  return useQuery({
    queryKey: monitoringKeys.kantors(),
    enabled,
    queryFn: async () => {
      const res = await fetch('/api/kantor/list', { credentials: 'include' })
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`)
      }
      const data = await res.json()
      if (data?.status === 'success' && Array.isArray(data.kantors) && data.kantors.length > 0) {
        writeSwrCache(NOC_SWR_PREFIX, 'kantor_list', data.kantors)
        return data.kantors
      }
      return []
    },
    initialData: () => {
      const cached = readSwrCache(NOC_SWR_PREFIX, 'kantor_list', 600_000)
      return Array.isArray(cached) && cached.length > 0 ? cached : undefined
    },
    initialDataUpdatedAt: () => 0,
    staleTime: 5 * 60_000,
  })
}
