import { useEffect } from 'react'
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
import { PanelHeader } from './PanelHeader'
import type { PanelId } from './panels'
import { Sources } from './Sources'
import { Timeline } from './Timeline'
import { Tracks, type TracksProps } from './Tracks'
import { Wind, type WindProps } from './Wind'

type PanelProps = {
  panel: PanelId
  selection: Selection
  today: string
  data: DataState
  tracks: TracksProps
  wind: WindProps
  compact: boolean
  onClose: () => void
}

/** O painel do ícone escolhido. Os outros não existem na página: nada roda escondido. */
export function Panel({ panel, selection, today, data, tracks, wind, compact, onClose }: PanelProps) {
  const { t, format } = useLanguage()
  // Com o detalhe aberto, o Esc é dele. O foco volta para o ícone só se estava no painel.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || event.defaultPrevented || document.querySelector('.detail')) return
      if (document.getElementById('panel')?.contains(document.activeElement)) {
        document.querySelector<HTMLElement>('.menu [aria-expanded="true"]')?.focus()
      }
      onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  // Só o miolo troca com o ícone: o nome do site, no topo, fica parado.
  return (
    <aside id="panel" className="panel" aria-label={t.panels[panel]}>
      <Brand />
      <div key={panel} className="panel-body">
        {panel === 'day' && (
          <>
            <PanelHeader title={t.panels.day}>
              {selection.kind === 'day' && <p className="small">{format.day(selection.day)}</p>}
            </PanelHeader>
            <DataStatus selection={selection} today={today} data={data} />
            <Clocks />
            <Timeline selection={selection} today={today} />
            <Legend />
            <p className="small">{t.disclaimer}</p>
          </>
        )}
        {panel === 'satellites' && <Tracks {...tracks} />}
        {panel === 'wind' && <Wind {...wind} />}
        {panel === 'facts' && <DataFact selection={selection} data={data} />}
        {panel === 'countries' && <Countries selection={selection} data={data} />}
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
