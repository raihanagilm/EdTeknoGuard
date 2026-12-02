import { QueryClient } from '@tanstack/react-query'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      gcTime: 10 * 60_000,
      refetchOnWindowFocus: true,
      refetchIntervalInBackground: false,
      retry: 1,
    },
  },
})

export const readSwrCache = (prefix, key, maxAgeMs = 600_000) => {
  try {
    const raw = sessionStorage.getItem(`${prefix}${key}`)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed.ts !== 'number' || (Date.now() - parsed.ts) > maxAgeMs) {
      return null
    }
    return parsed.data ?? null
  } catch (_) {
    return null
  }
}

export const writeSwrCache = (prefix, key, data) => {
  try {
    sessionStorage.setItem(`${prefix}${key}`, JSON.stringify({ ts: Date.now(), data }))
  } catch (_) {}
}

export const clearSwrCacheByPrefix = (prefix) => {
  try {
    Object.keys(sessionStorage).forEach((k) => {
      if (k.startsWith(prefix)) sessionStorage.removeItem(k)
    })
  } catch (_) {}
}
