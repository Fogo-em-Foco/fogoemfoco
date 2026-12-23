import { TRACK_COLORS } from '../data/tracks'
import type { Satellite } from '../data/types'
import type { TracksState } from '../data/useTracks'
import { useLanguage } from '../i18n/language'
import { SATELLITE_NAMES } from './satellites'

export type TracksProps = { on: boolean; onToggle: () => void; state: TracksState; onRetry: () => void }

export function Tracks({ on, onToggle, state, onRetry }: TracksProps) {
  const { t } = useLanguage()
  return (
    <section className="tracks">
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={t.tracksTitle}
        className="tracks-toggle"
        onClick={onToggle}
      >
        <span className="block-title">{t.tracksTitle}</span>
        {state.status === 'ready' && (
          <span className="tracks-names">
            {(Object.keys(TRACK_COLORS) as Satellite[]).map((satellite) => (
              <span key={satellite}>
                <i style={{ background: TRACK_COLORS[satellite] }} />
                {SATELLITE_NAMES[satellite]}
              </span>
            ))}
          </span>
        )}
        <span className="switch" aria-hidden="true" />
      </button>
      <div className="tracks-info" role="status">
        {state.status === 'loading' && <p className="small">{t.tracksLoading}</p>}
        {state.status === 'error' && (
          <p className="small">
            {t.tracksUnavailable}{' '}
            <button type="button" className="link-button" onClick={onRetry}>
              {t.retry}
            </button>
          </p>
        )}
        {state.status === 'ready' && <p className="small">{state.view.live ? t.tracksToday : t.tracksDay}</p>}
      </div>
    </section>
  )
}
