import { useCallback, useRef, useState, type CSSProperties } from 'react'
import './styles.css'
import type { Hotspot } from './data/types'
import { selectionFromPath } from './data/day'
import { useForecast } from './data/useForecast'
import { useHotspots } from './data/useHotspots'
import { useToday } from './data/useToday'
import { useTracks } from './data/useTracks'
import { useWind } from './data/useWind'
import { useLanguage } from './i18n/language'
import { useGlobe } from './map/useGlobe'
import { usePath } from './navigation'
import { DetectionDetail } from './ui/DetectionDetail'
import { MotionNotice } from './ui/MotionNotice'
import { Brand } from './ui/Brand'
import { DataNotice, DataStatus } from './ui/DataStatus'
import { Menu } from './ui/Menu'
import { Panel } from './ui/Panel'
import type { PanelId } from './ui/panels'
import { useLeaving, useSettled } from './ui/transitions'
import { COMPACT_QUERY, REDUCED_MOTION_QUERY, useMediaQuery } from './ui/useMediaQuery'

// O que a fileira de ícones cobre à esquerda no computador, sozinha e com um painel aberto.
const MENU_PX = 80
const PANEL_PX = 412

function App() {
  const { language, t } = useLanguage()
  const compact = useMediaQuery(COMPACT_QUERY)
  // Focos do dia abre no computador e nada abre no celular, até a pessoa escolher.
  const [choice, setChoice] = useState<PanelId | null | undefined>(undefined)
  const panel = choice === undefined ? (compact ? null : 'day') : choice

  const shownPanel = useLeaving(panel)

  const [selected, setSelected] = useState<Hotspot | null>(null)
  // Estável de propósito: se mudasse, o mapa seria recriado (e contaria de novo na cota).
  const select = useCallback((spot: Hotspot) => {
    setSelected(spot)
    // Em tela pequena o painel cobriria o detalhe.
    if (window.matchMedia(COMPACT_QUERY).matches) setChoice(null)
  }, [])
  const closePanel = useCallback(() => setChoice(null), [])
  const closeDetail = useCallback(() => setSelected(null), [])

  const today = useToday()
  const selection = selectionFromPath(usePath(), today)
  const day = selection.kind === 'day' ? selection.day : null
  const { data, retry } = useHotspots(day, day === today)

  // Os pontos das detecções, ligados ao abrir. Sem eles, o detalhe aberto não teria a que se referir.
  const [spotsOn, setSpotsOn] = useState(true)
  const toggleSpots = () => {
    setSpotsOn(!spotsOn)
    setSelected(null)
  }

  // Desligadas ao abrir; trocar de dia ou idioma mantém a escolha.
  const [tracksOn, setTracksOn] = useState(false)
  const tracks = useTracks(day, day === today, tracksOn)
  const [windOn, setWindOn] = useState(false)
  const wind = useWind(day, day === today, windOn)
  const [forecastOn, setForecastOn] = useState(false)
  // Amanhã, até a pessoa escolher outro dia.
  const [forecastAhead, setForecastAhead] = useState(1)
  const forecast = useForecast(day, day === today, forecastAhead, forecastOn)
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

  const covered = compact ? 0 : panel ? PANEL_PX : MENU_PX
  // Primeiro o painel, depois o globo.
  const globeCovered = useSettled(covered)
  const containerRef = useRef<HTMLDivElement>(null)
  // Só os pontos importam para o mapa: uma falha de atualização não os redesenha.
  const { status: globe, showDefaultView } = useGlobe(
    containerRef,
    day && data.status === 'ready' ? data.hotspots : null,
    spotsOn,
    tracks.state.view,
    wind.state.view?.data ?? null,
    forecast.state.view?.data ?? null,
    language,
    globeCovered,
    select,
  )

  const backToDefaultView = useCallback(() => {
    setSelected(null)
    showDefaultView()
  }, [showDefaultView])

  // Só quando o total está mesmo na tela.
  const totalShown = day !== null && data.status === 'ready' && (panel === 'day' || (compact && !panel))
  const totals = !totalShown ? '' : compact ? t.totalsInPanel : t.totalsBeside
  const message = {
    loading: t.globeLoading,
    ready: null,
    unavailable: `${t.globeUnavailable} ${totals}`.trim(),
    unsupported: null,
  }[globe]

  return (
    <div className="app" style={{ '--covered': `${covered}px` } as CSSProperties}>
      <h1 className="visually-hidden">{t.siteName}</h1>
      <Menu
        panel={panel}
        active={{ day: spotsOn, satellites: tracksOn, wind: windOn, forecast: forecastOn }}
        compact={compact}
        onPanel={setChoice}
      />
      <div className={shownPanel ? 'column column-open' : 'column'}>
        {/* No celular, com tudo fechado, o total do dia continua à vista. */}
        {!shownPanel && compact && (
          <aside className="card">
            <Brand />
            <DataStatus selection={selection} today={today} data={data} />
          </aside>
        )}
        <DataNotice selection={selection} today={today} data={data} onRetry={retry} />
        {shownPanel && (
          <Panel
            panel={shownPanel}
            // O primeiro painel já nasce na tela; só o que a pessoa abre entra com transição.
            enters={choice !== undefined}
            leaving={!panel}
            selection={selection}
            today={today}
            data={data}
            spotsOn={spotsOn}
            onSpots={toggleSpots}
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
            forecast={{
              day: day ?? today,
              isToday: !day || day === today,
              on: forecastOn,
              onToggle: () => setForecastOn(!forecastOn),
              ahead: forecastAhead,
              onAhead: setForecastAhead,
              state: forecast.state,
              onRetry: forecast.retry,
              spotsOn,
            }}
            compact={compact}
            onClose={closePanel}
          />
        )}
      </div>
      <main className="stage">
        <div className="globe" ref={containerRef} role="region" aria-label={t.globeLabel} />
        <p className="globe-message" role="status">
          {message}
        </p>
        {/* Sem WebGL, como no robô do Google, a apresentação do site no lugar de uma tela de erro. */}
        {globe === 'unsupported' && (
          <div className="about">
            {t.about.map((text) => (
              <p key={text}>{text}</p>
            ))}
          </div>
        )}
        {selected && <DetectionDetail spot={selected} onClose={closeDetail} onBack={backToDefaultView} />}
      </main>
      {motionNotice && <MotionNotice onClose={closeMotionNotice} />}
    </div>
  )
}

export default App
