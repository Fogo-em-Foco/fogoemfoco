import { useEffect, useState } from 'react'
import { fetchHotspots } from './api'
import type { HotspotsMeta, Hotspot } from './types'

export type DataState =
  | { status: 'loading' }
  | { status: 'ready'; meta: HotspotsMeta; hotspots: Hotspot[]; receivedAt: number }
  | { status: 'error'; message: string }

const REFRESH_INTERVAL_MS = 5 * 60 * 1000

export function useHotspots(
  hours: number,
  nonce = 0,
  refreshMs = REFRESH_INTERVAL_MS,
): DataState {
  const [state, setState] = useState<DataState>({ status: 'loading' })

  useEffect(() => {
    let controller = new AbortController()
    let timer: number | undefined
    let cancelled = false

    async function load(initial: boolean) {
      controller.abort()
      controller = new AbortController()
      const { signal } = controller

      if (initial) setState({ status: 'loading' })

      try {
        const response = await fetchHotspots({ hours, signal })
        if (cancelled || signal.aborted) return
        setState({
          status: 'ready',
          meta: response.meta,
          hotspots: response.hotspots,
          receivedAt: Date.now(),
        })
      } catch (error: unknown) {
        if (cancelled || signal.aborted) return
        // Numa atualização em segundo plano, mantém os dados anteriores na tela.
        setState((previous) => {
          if (!initial && previous.status === 'ready') return previous
          return {
            status: 'error',
            message: error instanceof Error ? error.message : 'falha ao carregar',
          }
        })
      }
    }

    void load(true)
    timer = window.setInterval(() => {
      void load(false)
    }, refreshMs)

    return () => {
      cancelled = true
      window.clearInterval(timer)
      controller.abort()
    }
  }, [hours, nonce, refreshMs])

  return state
}
