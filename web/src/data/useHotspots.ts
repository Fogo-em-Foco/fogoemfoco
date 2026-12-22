import { useEffect, useState } from 'react'
import { fetchHotspots } from './api'
import type { HotspotsMeta, Hotspot } from './types'

export type DataState =
  | { status: 'loading' }
  // receivedAt: quando chegou a última resposta boa. refreshFailed: a última atualização
  // em segundo plano falhou e os dados na tela são os dessa resposta anterior.
  | { status: 'ready'; meta: HotspotsMeta; hotspots: Hotspot[]; receivedAt: number; refreshFailed: boolean }
  | { status: 'error'; message: string }

const REFRESH_INTERVAL_MS = 10 * 60 * 1000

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
          hotspots: response.features,
          receivedAt: Date.now(),
          refreshFailed: false,
        })
      } catch (error: unknown) {
        if (cancelled || signal.aborted) return
        // A mensagem crua ("Failed to fetch", detalhe da API) fica só no console.
        console.warn('Falha ao carregar detecções:', error)
        // Numa atualização em segundo plano, mantém os dados anteriores na tela e marca a falha.
        setState((previous) => {
          if (!initial && previous.status === 'ready') {
            return previous.refreshFailed ? previous : { ...previous, refreshFailed: true }
          }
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
