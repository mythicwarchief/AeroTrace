import { useCallback, useEffect, useState } from "react"

import { api, formatApiError } from "@/lib/api-client"
import type {
  EnvironmentalCoverageResponse,
  HealthResponse,
  StationListResponse,
  VersionResponse,
} from "@/types/api"
import type { LiveConnectionStatus } from "@/components/layout/ModeToggle"

export type LoadState<T> = {
  data: T | null
  loading: boolean
  error: string | null
}

const loadingState = <T,>(): LoadState<T> => ({ data: null, loading: true, error: null })

/** Live connection reflects every endpoint loaded in this milestone, including health and version. */
export function getLiveConnectionStatus(states: Array<LoadState<unknown>>): LiveConnectionStatus {
  if (states.some((state) => state.loading)) return "checking"
  const failures = states.filter((state) => state.error !== null).length
  if (failures === 0) return "connected"
  if (failures === states.length) return "error"
  return "partial"
}

export function useLiveData() {
  const [health, setHealth] = useState<LoadState<HealthResponse>>(loadingState)
  const [version, setVersion] = useState<LoadState<VersionResponse>>(loadingState)
  const [coverage, setCoverage] = useState<LoadState<EnvironmentalCoverageResponse>>(loadingState)
  const [stations, setStations] = useState<LoadState<StationListResponse>>(loadingState)
  const [refreshIndex, setRefreshIndex] = useState(0)

  const refresh = useCallback(() => {
    setHealth(loadingState())
    setVersion(loadingState())
    setCoverage(loadingState())
    setStations(loadingState())
    setRefreshIndex((n) => n + 1)
  }, [])

  useEffect(() => {
    const controller = new AbortController()

    async function load() {
      const [healthResult, versionResult, coverageResult, stationsResult] = await Promise.allSettled([
        api.getHealth({ signal: controller.signal }),
        api.getVersion({ signal: controller.signal }),
        api.getEnvironmentalCoverage({}, { signal: controller.signal }),
        api.getStations({ limit: 100 }, { signal: controller.signal }),
      ])

      if (controller.signal.aborted) return

      setHealth(
        healthResult.status === "fulfilled"
          ? { data: healthResult.value, loading: false, error: null }
          : { data: null, loading: false, error: formatApiError(healthResult.reason) },
      )
      setVersion(
        versionResult.status === "fulfilled"
          ? { data: versionResult.value, loading: false, error: null }
          : { data: null, loading: false, error: formatApiError(versionResult.reason) },
      )
      setCoverage(
        coverageResult.status === "fulfilled"
          ? { data: coverageResult.value, loading: false, error: null }
          : { data: null, loading: false, error: formatApiError(coverageResult.reason) },
      )
      setStations(
        stationsResult.status === "fulfilled"
          ? { data: stationsResult.value, loading: false, error: null }
          : { data: null, loading: false, error: formatApiError(stationsResult.reason) },
      )
    }

    void load()

    return () => {
      controller.abort()
    }
  }, [refreshIndex])

  return { health, version, coverage, stations, refresh, refreshIndex }
}
