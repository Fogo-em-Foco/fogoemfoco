import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchHotspots } from './api'
import type { HotspotsMeta, Hotspot } from './types'

export type DataState =
  | { status: 'loading' }
  // receivedAt: quando chegou a última resposta boa. refreshFailed: a última atualização
  // em segundo plano falhou e os dados na tela são os dessa resposta anterior.
  | { status: 'ready'; meta: HotspotsMeta; hotspots: Hotspot[]; receivedAt: number; refreshFailed: boolean }
  | { status: 'error' }

const LOADING: DataState = { status: 'loading' }
const REFRESH_INTERVAL_MS = 10 * 60 * 1000

/** Detecções de um dia UTC; ``null`` não pede nada. Só hoje se atualiza sozinho. */
export function useHotspots(day: string | null, isToday: boolean): { data: DataState; retry: () => void } {
  const [loaded, setLoaded] = useState<{ day: string | null; state: DataState }>({ day, state: LOADING })
  const reloadRef = useRef<() => void>(() => {})

  useEffect(() => {
    if (!day) return
    let controller = new AbortController()
    let failed = false

    async function load(background: boolean) {
      controller.abort()
      controller = new AbortController()
      const { signal } = controller
      if (!background) setLoaded({ day, state: LOADING })
      try {
        const response = await fetchHotspots({ date: day!, signal })
        if (signal.aborted) return
        failed = false
        setLoaded({
          day,
          state: {
            status: 'ready',
            meta: response.meta,
            hotspots: response.features,
            receivedAt: Date.now(),
            refreshFailed: false,
          },
        })
      } catch (error: unknown) {
        if (signal.aborted) return
        // A mensagem crua ("Failed to fetch", detalhe da API) fica só no console.
        console.warn('Falha ao carregar detecções:', error)
        failed = true
        // Numa atualização em segundo plano, mantém os dados anteriores na tela e marca a falha.
        setLoaded((previous) =>
          background && previous.day === day && previous.state.status === 'ready'
            ? { day, state: { ...previous.state, refreshFailed: true } }
            : { day, state: { status: 'error' } },
        )
      }
    }

    void load(false)
    reloadRef.current = () => void load(false)
    // Um dia passado não muda: só se tenta de novo se ele falhou.
    const timer = window.setInterval(() => {
      if (isToday || failed) void load(true)
    }, REFRESH_INTERVAL_MS)

    return () => {
      window.clearInterval(timer)
      controller.abort()
    }
  }, [day, isToday])

  const retry = useCallback(() => reloadRef.current(), [])
  // Na troca de dia, os dados do dia anterior nunca aparecem com a data nova.
  return { data: loaded.day === day ? loaded.state : LOADING, retry }
}
