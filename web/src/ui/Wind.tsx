import type { WindState } from '../data/useWind'
import { useLanguage } from '../i18n/language'
import { Switch } from './Switch'

export type WindProps = { on: boolean; onToggle: () => void; state: WindState; onRetry: () => void }

/** Uma linha só. O horário é o do arquivo do modelo, então só aparece com o vento na tela. */
export function Wind({ on, onToggle, state, onRetry }: WindProps) {
  const { t, format } = useLanguage()
  return (
    <section className="wind">
      <h2 className="block-title">{t.windTitle}</h2>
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
      <Switch on={on} label={t.windTitle} onToggle={onToggle} />
    </section>
  )
}
