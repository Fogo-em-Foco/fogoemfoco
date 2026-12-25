import type { Map as MapboxMap } from 'mapbox-gl'
import { useCallback, useEffect, useRef, useState, type RefObject } from 'react'
import { fetchMapboxToken } from '../data/api'
import type { Hotspot } from '../data/types'
import type { Forecast } from '../data/forecast'
import type { TracksView } from '../data/useTracks'
import type { WindField } from '../data/wind'
import type { Language } from '../i18n/strings'

export type GlobeStatus = 'loading' | 'ready' | 'unavailable' | 'unsupported'

// Rede parada não dispara erro: depois disto a mensagem aparece, e some se o globo carregar.
const SLOW_LOAD_MS = 30_000
const NO_HOTSPOTS: Hotspot[] = []

function hasWebGl2(): boolean {
  const context = document.createElement('canvas').getContext('webgl2')
  context?.getExtension('WEBGL_lose_context')?.loseContext()
  return context !== null
}

/** Cria o globo uma vez (cada criação conta na cota do Mapbox) e o mantém em dia. */
export function useGlobe(
  containerRef: RefObject<HTMLDivElement | null>,
  hotspots: Hotspot[] | null,
  spotsOn: boolean,
  tracks: TracksView | null,
  wind: WindField | null,
  forecast: Forecast | null,
  language: Language,
  coveredLeft: number,
  onSelect: (spot: Hotspot) => void,
): { status: GlobeStatus; showDefaultView: () => void } {
  const [status, setStatus] = useState<GlobeStatus>('loading')
  const mapRef = useRef<MapboxMap | null>(null)
  // O mapa lê os valores mais recentes ao terminar de carregar, mesmo que cheguem antes dele.
  const hotspotsRef = useRef<Hotspot[]>(NO_HOTSPOTS)
  const languageRef = useRef(language)
  const spotsOnRef = useRef(spotsOn)
  const coveredLeftRef = useRef(coveredLeft)
  const moduleRef = useRef<typeof import('./globe') | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    // O Mapbox só acompanha a janela; o contêiner pode mudar sem ela.
    const resizer = new ResizeObserver(() => mapRef.current?.resize())

    function discard() {
      window.clearTimeout(timer)
      resizer.disconnect()
      const map = mapRef.current
      mapRef.current = null
      map?.remove()
    }

    async function start() {
      if (!hasWebGl2()) {
        setStatus('unsupported')
        return
      }
      timer = window.setTimeout(() => setStatus('unavailable'), SLOW_LOAD_MS)
      try {
        const token = await fetchMapboxToken(controller.signal)
        if (controller.signal.aborted) return
        if (!token) throw new Error('sem token')
        // Só baixa a biblioteca do mapa quando ela vai ser usada.
        const globe = await import('./globe')
        if (controller.signal.aborted || !containerRef.current) return
        moduleRef.current = globe
        mapRef.current = globe.createGlobe({
          container: containerRef.current,
          token,
          language: languageRef.current,
          getHotspots: () => hotspotsRef.current,
          getSpotsOn: () => spotsOnRef.current,
          coveredLeft: coveredLeftRef.current,
          onSelect,
          onReady: () => {
            window.clearTimeout(timer)
            setStatus('ready')
          },
          onFailure: () => {
            discard()
            setStatus('unavailable')
          },
        })
        resizer.observe(containerRef.current)
      } catch (error: unknown) {
        if (controller.signal.aborted) return
        console.warn('Globo indisponível:', error instanceof Error ? error.message : 'erro')
        discard()
        setStatus('unavailable')
      }
    }

    void start()
    return () => {
      controller.abort()
      discard()
    }
  }, [containerRef, onSelect])

  useEffect(() => {
    // Sem dados (carregando outro dia, falha), os pontos do dia anterior saem do globo.
    if (hotspotsRef.current === (hotspots ?? NO_HOTSPOTS)) return
    hotspotsRef.current = hotspots ?? NO_HOTSPOTS
    if (mapRef.current) moduleRef.current?.updateHotspots(mapRef.current, hotspotsRef.current)
  }, [hotspots])

  useEffect(() => {
    languageRef.current = language
    if (mapRef.current) moduleRef.current?.setGlobeLanguage(mapRef.current, language)
  }, [language])

  useEffect(() => {
    if (coveredLeftRef.current === coveredLeft) return
    coveredLeftRef.current = coveredLeft
    if (mapRef.current) moduleRef.current?.setCoveredLeft(mapRef.current, coveredLeft)
  }, [coveredLeft])

  useEffect(() => {
    spotsOnRef.current = spotsOn
    if (status === 'ready' && mapRef.current) moduleRef.current?.showSpots(mapRef.current, spotsOn)
  }, [spotsOn, status])

  // Só com o globo pronto: a camada entra atrás dos pontos, que precisam existir.
  useEffect(() => {
    if (status === 'ready' && mapRef.current) moduleRef.current?.showTracks(mapRef.current, tracks)
  }, [tracks, status])

  useEffect(() => {
    if (status === 'ready' && mapRef.current) moduleRef.current?.showWind(mapRef.current, wind)
  }, [wind, status])

  useEffect(() => {
    if (status === 'ready' && mapRef.current) moduleRef.current?.showForecast(mapRef.current, forecast)
  }, [forecast, status])

  const showDefaultView = useCallback(() => {
    if (mapRef.current) moduleRef.current?.flyToDefaultView(mapRef.current)
  }, [])

  return { status, showDefaultView }
}
