import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Selection } from '../data/day'
import type { DataState } from '../data/useHotspots'
import { useLanguage } from '../i18n/language'
import { Brand } from './Brand'
import { Clocks } from './Clocks'
import { Countries } from './Countries'
import { DataFact } from './DataFact'
import { DataStatus } from './DataStatus'
import { Legend } from './Legend'
import { Links } from './Links'
import { Forecast, type ForecastProps } from './Forecast'
import { PanelHeader } from './PanelHeader'
import type { PanelId } from './panels'
import { Sources } from './Sources'
import { Switch } from './Switch'
import { Timeline } from './Timeline'
import { Tracks, type TracksProps } from './Tracks'
import { REDUCED_MOTION_QUERY } from './useMediaQuery'
import { Wind, type WindProps } from './Wind'

type PanelProps = {
  panel: PanelId
  enters: boolean
  leaving: boolean
  selection: Selection
  today: string
  data: DataState
  spotsOn: boolean
  onSpots: () => void
  tracks: TracksProps
  wind: WindProps
  forecast: ForecastProps
  compact: boolean
  onClose: () => void
}

/** O painel do ícone escolhido. Os outros não existem na página: nada roda escondido. */
export function Panel({ panel, enters, leaving, selection, today, data, spotsOn, onSpots, tracks, wind, forecast, compact, onClose }: PanelProps) {
  const { t, format } = useLanguage()
  const panelRef = useRef<HTMLElement>(null)
  const lastRef = useRef({ panel, height: 0 })
  const resizeRef = useRef<Animation | undefined>(undefined)
  const [entered] = useState(enters)
  const [first, setFirst] = useState<PanelId | null>(panel)
  if (first !== null && first !== panel) setFirst(null)

  // Outro ícone: a moldura vai da altura à vista até a nova em vez de pular. Mede a cada desenho,
  // porque a altura também muda quando chegam dados.
  useLayoutEffect(() => {
    const element = panelRef.current!
    const last = lastRef.current
    const running = resizeRef.current?.playState === 'running'
    if (last.panel === panel && running) return
    // Troca no meio da animação: parte da altura à vista e mede a nova sem a animação.
    const from = running ? element.offsetHeight : last.height
    resizeRef.current?.cancel()
    const height = element.offsetHeight
    lastRef.current = { panel, height }
    if (last.panel === panel || from === height) return
    if (window.matchMedia(REDUCED_MOTION_QUERY).matches) return
    resizeRef.current = element.animate?.([{ height: `${from}px` }, { height: `${height}px` }], {
      duration: 200,
      easing: 'ease-out',
    })
  })

  // Com o detalhe aberto, o Esc é dele. O foco volta para o ícone só se estava no painel.
  useEffect(() => {
    if (leaving) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || event.defaultPrevented || document.querySelector('.detail')) return
      if (document.getElementById('panel')?.contains(document.activeElement)) {
        document.querySelector<HTMLElement>('.menu [aria-expanded="true"]')?.focus()
      }
      onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose, leaving])

  // Só o miolo troca com o ícone: o nome do site, no topo, fica parado.
  return (
    <aside
      ref={panelRef}
      id="panel"
      className={leaving ? 'panel panel-leaving' : entered ? 'panel panel-entering' : 'panel'}
      aria-label={t.panels[panel]}
      inert={leaving}
    >
      <Brand />
      <div key={panel} className={first ? 'panel-body' : 'panel-body panel-body-entering'}>
        {panel === 'day' && (
          <>
            <PanelHeader title={t.panels.day}>
              {selection.kind === 'day' && <p className="small">{format.day(selection.day)}</p>}
            </PanelHeader>
            <DataStatus selection={selection} today={today} data={data} />
            <Clocks />
            <Timeline selection={selection} today={today} />
            <div className="panel-header">
              <p>{t.showSpots}</p>
              <Switch on={spotsOn} label={t.showSpots} onToggle={onSpots} />
            </div>
            <Legend />
            <p className="small">{t.disclaimer}</p>
          </>
        )}
        {panel === 'satellites' && <Tracks {...tracks} />}
        {panel === 'wind' && <Wind {...wind} />}
        {panel === 'facts' && <DataFact selection={selection} data={data} />}
        {panel === 'countries' && <Countries selection={selection} data={data} />}
        {panel === 'forecast' && <Forecast {...forecast} />}
        {panel === 'sources' && (
          <>
            <Sources />
            {compact && <Links />}
          </>
        )}
      </div>
    </aside>
  )
}
