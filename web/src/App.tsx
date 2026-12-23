import { useCallback, useRef, useState, type CSSProperties } from 'react'
import './styles.css'
import type { Hotspot } from './data/types'
import { selectionFromPath } from './data/day'
import { useHotspots } from './data/useHotspots'
import { useToday } from './data/useToday'
import { useTracks } from './data/useTracks'
import { useWind } from './data/useWind'
import { useLanguage } from './i18n/language'
import { useGlobe } from './map/useGlobe'
import { usePath } from './navigation'
import { DetectionDetail } from './ui/DetectionDetail'
import { MotionNotice } from './ui/MotionNotice'
import { Sidebar } from './ui/Sidebar'
import { COMPACT_QUERY, REDUCED_MOTION_QUERY, useMediaQuery } from './ui/useMediaQuery'

// A descrição em português cabe numa linha e o ✕ fica com 20 px de cada lado.
const SIDEBAR_PX = 416

function App() {
  const { language, t } = useLanguage()
  const compact = useMediaQuery(COMPACT_QUERY)
  // Aberta no computador e fechada no celular, até a pessoa escolher.
  const [choice, setChoice] = useState<boolean | null>(null)
  const open = choice ?? !compact

  const [selected, setSelected] = useState<Hotspot | null>(null)
  // Estável de propósito: se mudasse, o mapa seria recriado (e contaria de novo na cota).
  const select = useCallback((spot: Hotspot) => {
    setSelected(spot)
    // Em tela pequena o painel cobriria o detalhe.
    if (window.matchMedia(COMPACT_QUERY).matches) setChoice(false)
  }, [])
  const closeDetail = useCallback(() => setSelected(null), [])

  const today = useToday()
  const selection = selectionFromPath(usePath(), today)
  const day = selection.kind === 'day' ? selection.day : null
  const { data, retry } = useHotspots(day, day === today)

  // Desligadas ao abrir; trocar de dia ou idioma mantém a escolha.
  const [tracksOn, setTracksOn] = useState(false)
  const tracks = useTracks(day, day === today, tracksOn)
  const [windOn, setWindOn] = useState(false)
  const wind = useWind(day, day === today, windOn)
  // Com movimento reduzido o vento não liga: o clique explica por quê. Só um novo clique repete o aviso.
  const reducedMotion = useMediaQuery(REDUCED_MOTION_QUERY)
  const [motionNotice, setMotionNotice] = useState(false)
  if (reducedMotion && windOn) setWindOn(false)
  if (!reducedMotion && motionNotice) setMotionNotice(false)
  const closeMotionNotice = useCallback(() => setMotionNotice(false), [])

  // Outro dia fecha o detalhe: a detecção não existe nos dados novos.
  const [detailDay, setDetailDay] = useState(day)
  if (detailDay !== day) {
    setDetailDay(day)
    setSelected(null)
  }

  const containerRef = useRef<HTMLDivElement>(null)
  // Só os pontos importam para o mapa: uma falha de atualização não os redesenha.
  const { status: globe, showDefaultView } = useGlobe(
    containerRef,
    day && data.status === 'ready' ? data.hotspots : null,
    tracks.state.view,
    wind.state.view?.data ?? null,
    language,
    open && !compact ? SIDEBAR_PX : 0,
    select,
  )

  const backToDefaultView = useCallback(() => {
    setSelected(null)
    showDefaultView()
  }, [showDefaultView])

  const totals = compact ? t.totalsInPanel : t.totalsBeside
  const message = {
    loading: t.globeLoading,
    ready: null,
    unavailable: `${t.globeUnavailable} ${totals}`,
    unsupported: `${t.globeUnsupported} ${totals}`,
  }[globe]

  return (
    <div className={open ? 'app app-open' : 'app'} style={{ '--sidebar': `${SIDEBAR_PX}px` } as CSSProperties}>
      <Sidebar
        selection={selection}
        today={today}
        data={data}
        onRetry={retry}
        tracks={{
          // Data inválida não tem dia: vale a nota de hoje.
          isToday: !day || day === today,
          on: tracksOn,
          onToggle: () => setTracksOn(!tracksOn),
          state: tracks.state,
          onRetry: tracks.retry,
        }}
        wind={{
          on: windOn,
          onToggle: () => (reducedMotion ? setMotionNotice(true) : setWindOn(!windOn)),
          state: wind.state,
          onRetry: wind.retry,
        }}
        open={open}
        onToggle={() => setChoice(!open)}
      />
      <main className="stage">
        <div className="globe" ref={containerRef} role="region" aria-label={t.globeLabel} />
        <p className="globe-message" role="status">
          {message}
        </p>
        {selected && <DetectionDetail spot={selected} onClose={closeDetail} onBack={backToDefaultView} />}
      </main>
      {motionNotice && <MotionNotice onClose={closeMotionNotice} />}
    </div>
  )
}

export default App
