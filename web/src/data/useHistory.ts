import { useEffect, useState } from 'react'
import { fetchHistory } from './api'
import type { HistoryResponse } from './types'

export type HistoryState =
  | { status: 'loading' }
  | { status: 'ready'; data: HistoryResponse }
  // Sem banco ou com erro: a seção some, sem mensagem para quem visita.
  | { status: 'unavailable' }

// O job grava uma vez por dia; uma consulta por hora basta.
const REFRESH_INTERVAL_MS = 60 * 60 * 1000

export function useHistory(days: number): HistoryState {
  const [state, setState] = useState<HistoryState>({ status: 'loading' })

  useEffect(() => {
    let controller = new AbortController()
    let cancelled = false

    async function load() {
      controller.abort()
      controller = new AbortController()
      const { signal } = controller
      try {
        const data = await fetchHistory(days, signal)
        if (cancelled || signal.aborted) return
        setState(data.days.length > 0 ? { status: 'ready', data } : { status: 'unavailable' })
      } catch (error: unknown) {
        if (cancelled || signal.aborted) return
        console.warn('Histórico indisponível:', error)
        // Numa nova tentativa que falha, mantém o histórico que já estava na tela.
        setState((previous) => (previous.status === 'ready' ? previous : { status: 'unavailable' }))
      }
    }

    void load()
    const timer = window.setInterval(() => void load(), REFRESH_INTERVAL_MS)
    return () => {
      cancelled = true
      window.clearInterval(timer)
      controller.abort()
    }
  }, [days])

  return state
}
