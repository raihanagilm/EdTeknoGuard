import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { BillingService, LogsService, QuotaService, TicketsService } from '../services/api'

const TABLE_STALE_TIME_MS = 25_000
const TABLE_GC_TIME_MS = 5 * 60_000

export function useCustomersTableQuery(params) {
  return useQuery({
    queryKey: ['noc', 'customers', params],
    queryFn: async ({ signal }) => {
      const {
        page,
        limit,
        sortField,
        sortDir,
        activeOffice,
        search,
        filterStatus,
        filterBillingMode,
        filterPop,
      } = params
      let url = `/api/customers?page=${page}&limit=${limit}&sort_by=${sortField}&sort_dir=${sortDir}`
      if (activeOffice && activeOffice !== 'all') url += `&kantor=${encodeURIComponent(activeOffice)}`
      if (search && search.trim()) url += `&q=${encodeURIComponent(search.trim())}`
      if (filterStatus && filterStatus !== 'ALL') url += `&status=${encodeURIComponent(filterStatus)}`
      if (filterBillingMode && filterBillingMode !== 'ALL') url += `&billing_mode=${encodeURIComponent(filterBillingMode)}`
      if (filterPop && filterPop !== 'ALL') url += `&pop=${encodeURIComponent(filterPop)}`

      const res = await fetch(url, { signal })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const json = await res.json()
      if (json.data) {
        return {
          customers: json.data,
          totalRecords: json.total || json.data.length,
          stats: json.stats || null,
          pops: Array.isArray(json.pops) ? json.pops : [],
        }
      }
      if (Array.isArray(json)) {
        return { customers: json, totalRecords: json.length, stats: null, pops: [] }
      }
      return { customers: [], totalRecords: 0, stats: null, pops: [] }
    },
    placeholderData: keepPreviousData,
    staleTime: TABLE_STALE_TIME_MS,
    gcTime: TABLE_GC_TIME_MS,
    refetchOnWindowFocus: false,
  })
}

export function useBillingTableQuery(params) {
  return useQuery({
    queryKey: ['noc', 'billing', params],
    queryFn: async () => {
      const res = await BillingService.getOverview({
        kantor: params.activeOffice,
        q: params.searchQuery,
        status: params.statusFilter,
        billing_mode: params.billingModeFilter,
        sort_by: params.sortField || undefined,
        sort_dir: params.sortDir || undefined,
        page: params.page,
        limit: params.limit,
      })
      const items = Array.isArray(res?.data) ? res.data : (Array.isArray(res) ? res : [])
      return {
        data: items,
        summary: res?.summary || {},
        pagination: res?.pagination || { page: 1, limit: params.limit, total_records: 0, total_pages: 1 },
      }
    },
    placeholderData: keepPreviousData,
    staleTime: TABLE_STALE_TIME_MS,
    gcTime: TABLE_GC_TIME_MS,
    refetchOnWindowFocus: false,
  })
}

export function useOpticalLogsTableQuery(params, enabled = true) {
  return useQuery({
    queryKey: ['noc', 'optical-logs', params],
    enabled,
    queryFn: async () => {
      const reqParams = {
        page: params.page,
        limit: params.limit,
        range: params.filterRange,
        sort_by: params.sortField,
        sort_dir: params.sortDir,
      }
      if (params.activeOffice && params.activeOffice !== 'all') reqParams.kantor = params.activeOffice
      if (params.search) reqParams.q = params.search
      if (params.filterStatus) reqParams.status = params.filterStatus
      if (params.filterRange === 'custom') {
        reqParams.start_date = params.appliedStartDate
        reqParams.end_date = params.appliedEndDate
      }
      const res = await LogsService.list(reqParams)
      if (!res?.ok || !res?.data) throw new Error(res?.message || 'Gagal memuat log optik')
      const rawList = res.data.data || res.data.logs || []
      const total = res.data.total || res.data.total_count || rawList.length
      return {
        logs: rawList,
        totalCount: total,
        totalPages: Math.ceil(total / params.limit) || 1,
        minDate: res.data.min_date || '',
        summary: res.data.summary || { total_records: total, normal: 0, warning: 0, critical: 0, los: 0 },
      }
    },
    placeholderData: keepPreviousData,
    staleTime: TABLE_STALE_TIME_MS,
    gcTime: TABLE_GC_TIME_MS,
    refetchOnWindowFocus: false,
  })
}

export function useTicketsTableQuery(activeOffice, filterStatus) {
  return useQuery({
    queryKey: ['noc', 'tickets', activeOffice, filterStatus],
    queryFn: async () => {
      const res = await TicketsService.list(filterStatus)
      if (!res?.ok || !res?.data) throw new Error(res?.message || 'Gagal memuat daftar tiket')
      return res.data.tickets || []
    },
    placeholderData: keepPreviousData,
    staleTime: 15_000,
    gcTime: TABLE_GC_TIME_MS,
    refetchInterval: 10_000,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: false,
  })
}

export function useQuotaTableQuery(activeOffice) {
  return useQuery({
    queryKey: ['noc', 'quota', activeOffice],
    queryFn: async () => {
      const res = await QuotaService.getOverview(activeOffice)
      if (!res?.ok || !res?.data) throw new Error(res?.message || 'Gagal memuat data kuota')
      return {
        quotaList: res.data.quota || res.data.data || [],
        paketOptions: res.data.paket_options || [],
        currentPeriod: res.data.current_period || '',
        activeKantor: res.data.active_kantor || activeOffice,
      }
    },
    placeholderData: keepPreviousData,
    staleTime: TABLE_STALE_TIME_MS,
    gcTime: TABLE_GC_TIME_MS,
    refetchOnWindowFocus: false,
  })
}
