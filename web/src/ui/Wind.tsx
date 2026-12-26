import type { WindState } from '../data/useWind'
import { useLanguage } from '../i18n/language'
import { PanelHeader } from './PanelHeader'
import { Switch } from './Switch'

export type WindProps = { on: boolean; onToggle: () => void; state: WindState; onRetry: () => void }

/** O horário é o do arquivo do modelo, então só aparece com o vento na tela. */
export function Wind({ on, onToggle, state, onRetry }: WindProps) {
  const { t, format } = useLanguage()
  return (
    <section className="wind">
      <PanelHeader title={t.windTitle}>
        <Switch on={on} label={t.windTitle} onToggle={onToggle} />
      </PanelHeader>
      <p className="small">{t.windNote}</p>
      <div className="wind-legend">
        <p>{t.windSpeed}</p>
        <div className="wind-scale" aria-hidden="true" />
        <div className="wind-limits">
          <span>{t.windSpeedFrom}</span>
          <span>{t.windSpeedTo}</span>
        </div>
        <p className="small">{t.windNoColor}</p>
      </div>
      <p className="small" role="status">
        {state.status === 'loading' && t.windLoading}
        {state.status === 'error' && (
          <>
            {t.windUnavailable}{' '}
            <button type="button" className="link-button" onClick={onRetry}>
              {t.retry}
            </button>
          </>
        )}
        {state.status === 'ready' &&
          (state.view.live ? t.windToday : t.windDay)(format.hour(new Date(state.view.data.time)))}
      </p>
    </section>
  )
}
