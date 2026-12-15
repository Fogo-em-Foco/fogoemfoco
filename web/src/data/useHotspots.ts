import { useEffect, useState } from 'react'
import { fetchHotspots } from './api'
import type { HotspotsMeta, Hotspot } from './types'

export type DataState =
  | { status: 'loading' }
  | { status: 'ready'; meta: HotspotsMeta; hotspots: Hotspot[] }
  | { status: 'error'; message: string }

export function useHotspots(hours: number, nonce = 0): DataState {
  const [state, setState] = useState<DataState>({ status: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    setState({ status: 'loading' })

    fetchHotspots({ hours, signal: controller.signal })
      .then((response) => {
        setState({ status: 'ready', meta: response.meta, hotspots: response.hotspots })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setState({ status: 'error', message: error instanceof Error ? error.message : 'falha ao carregar' })
      })

    return () => controller.abort()
  }, [hours, nonce])

  return state
}
