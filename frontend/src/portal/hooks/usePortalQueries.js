import { useQuery } from '@tanstack/react-query'
import { PortalDashboardService } from '../services/portalApi'

export const portalKeys = {
  dashboard: () => ['portal', 'dashboard'],
}

export function usePortalDashboardQuery({ enabled = true, initialData } = {}) {
  return useQuery({
    queryKey: portalKeys.dashboard(),
    enabled,
    queryFn: async () => {
      const res = await PortalDashboardService.getDashboard()
      if (!res?.ok || !res?.data?.ok) {
        throw new Error(`HTTP ${res?.status || 500}`)
      }
      return res.data
    },
    initialData,
    initialDataUpdatedAt: initialData ? () => 0 : undefined,
    staleTime: 30_000,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
  })
}
