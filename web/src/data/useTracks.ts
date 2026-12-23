import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { fetchTracks } from './api'
import { coversOrbit, type TracksResponse } from './tracks'
import { useMinute } from './useToday'

/** ``live``: hoje, a última volta com o satélite andando; senão, o dia inteiro. */
export type TracksView = { tracks: TracksResponse; live: boolean }
export type TracksState = { status: 'off' | 'loading' | 'error'; view: null } | { status: 'ready'; view: TracksView }

type Loaded = { day: string; tracks: TracksResponse | null }

const RETRY_MS = 60_000

/** Trajetórias do dia, só com a camada ligada. Um pedido por dia: a resposta já traz o dia todo. */
export function useTracks(day: string | null, isToday: boolean, on: boolean) {
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [attempt, setAttempt] = useState(0)
  // Desligar e ligar, ou voltar a um dia já visto, não pede de novo.
  const seen = useRef(new Map<string, TracksResponse>())
  const last = useRef<TracksResponse | null>(null)

  useEffect(() => {
    if (!on || !day) return
    const known = seen.current.get(day)
    const controller = new AbortController()
    let timer: number | undefined
    const request = known ? Promise.resolve(known) : fetchTracks(day, controller.signal)
    request.then(
      (tracks) => {
        if (controller.signal.aborted) return
        seen.current.set(day, tracks)
        last.current = tracks
        setLoaded({ day, tracks })
      },
      (error: unknown) => {
        if (controller.signal.aborted) return
        console.warn('Falha ao carregar trajetórias:', error)
        // À meia-noite, a resposta anterior ainda vale 15 minutos: segue com ela e tenta de novo.
        // Depois disso fica o aviso com o botão, sem insistir com o CelesTrak.
        if (isToday && last.current && coversOrbit(last.current, Date.now())) {
          timer = window.setTimeout(() => setAttempt((count) => count + 1), RETRY_MS)
        } else {
          setLoaded({ day, tracks: null })
        }
      },
    )
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [day, isToday, on, attempt])

  const retry = useCallback(() => {
    setLoaded(null)
    setAttempt((count) => count + 1)
  }, [])

  // Às 00:00 UTC "hoje" muda de dia: a volta atual segue na tela até chegar a resposta nova.
  // Se o computador dormiu e ela já não alcança agora, o satélite ficaria parado no lugar errado.
  const minute = useMinute()
  const stillGood = isToday && !!loaded?.tracks && coversOrbit(loaded.tracks, minute)

  const state = useMemo((): TracksState => {
    if (!on || !day) return { status: 'off', view: null }
    if (!loaded) return { status: 'loading', view: null }
    if (loaded.day !== day && !stillGood) return { status: 'loading', view: null }
    if (!loaded.tracks) return { status: 'error', view: null }
    return { status: 'ready', view: { tracks: loaded.tracks, live: isToday } }
  }, [on, day, isToday, loaded, stillGood])

  return { state, retry }
}
