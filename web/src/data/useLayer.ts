import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useMinute } from './useToday'

export type LayerView<T> = { data: T; live: boolean }

export type LayerState<T> =
  | { status: 'off'; view: null }
  | { status: 'loading'; view: null }
  | { status: 'error'; view: null }
  | { status: 'ready'; view: LayerView<T> }

const RETRY_MS = 60_000

/** Dados de uma camada do globo, pedidos só com ela ligada: um pedido por ``key`` (dia ou hora).

    ``live``: hoje. Quando a ``key`` vira com a página aberta, a resposta anterior segue na tela até a
    nova chegar, enquanto ``covers`` disser que ela ainda serve para agora. ``fetcher`` e ``covers``
    precisam ser estáveis (funções do módulo). */
export function useLayer<T>(
  key: string | null,
  live: boolean,
  on: boolean,
  fetcher: (key: string, signal: AbortSignal) => Promise<T>,
  covers: (data: T, now: number) => boolean,
) {
  const [loaded, setLoaded] = useState<{ key: string; data: T | null } | null>(null)
  const [attempt, setAttempt] = useState(0)
  // Desligar e ligar, ou voltar a um dia já visto, não pede de novo.
  const seen = useRef(new Map<string, T>())
  const last = useRef<{ key: string; data: T } | null>(null)

  useEffect(() => {
    if (!on || !key) return
    const known = seen.current.get(key)
    const controller = new AbortController()
    let timer: number | undefined
    const request = known ? Promise.resolve(known) : fetcher(key, controller.signal)
    request.then(
      (data) => {
        if (controller.signal.aborted) return
        seen.current.set(key, data)
        last.current = { key, data }
        setLoaded(last.current)
      },
      (error: unknown) => {
        if (controller.signal.aborted) return
        console.warn('Falha ao carregar uma camada do globo:', error)
        // A resposta anterior ainda vale um pouco: segue com ela e tenta de novo.
        // Depois disso fica o aviso com o botão, sem insistir com a fonte.
        if (live && last.current && covers(last.current.data, Date.now())) {
          // Um dia passado que falhou pode ter ocupado o lugar dela.
          setLoaded(last.current)
          timer = window.setTimeout(() => setAttempt((count) => count + 1), RETRY_MS)
        } else {
          setLoaded({ key, data: null })
        }
      },
    )
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [key, live, on, attempt, fetcher, covers])

  const retry = useCallback(() => {
    setLoaded(null)
    setAttempt((count) => count + 1)
  }, [])

  // Se o computador dormiu e a resposta já não alcança agora, ela mostraria algo que passou.
  const minute = useMinute()
  const stillGood = live && !!loaded?.data && covers(loaded.data, minute)

  const state = useMemo((): LayerState<T> => {
    if (!on || !key) return { status: 'off', view: null }
    if (!loaded) return { status: 'loading', view: null }
    if (loaded.key !== key && !stillGood) return { status: 'loading', view: null }
    if (!loaded.data) return { status: 'error', view: null }
    return { status: 'ready', view: { data: loaded.data, live } }
  }, [on, key, live, loaded, stillGood])

  return { state, retry }
}
