import { TRACK_COLORS } from '../data/tracks'
import type { Satellite } from '../data/types'
import type { TracksState } from '../data/useTracks'
import { useLanguage } from '../i18n/language'
import { SATELLITE_NAMES } from './satellites'

export type TracksProps = { isToday: boolean; on: boolean; onToggle: () => void; state: TracksState; onRetry: () => void }

/** Só o interruptor muda: nomes e nota ficam sempre à vista, e a altura do bloco não varia. */
export function Tracks({ isToday, on, onToggle, state, onRetry }: TracksProps) {
  const { t } = useLanguage()
  return (
    <section className="tracks">
      <div className="tracks-row">
        <h2 className="block-title">{t.tracksTitle}</h2>
        <ul className="tracks-names">
          {(Object.keys(TRACK_COLORS) as Satellite[]).map((satellite) => (
            <li key={satellite}>
              <span style={{ background: TRACK_COLORS[satellite] }} aria-hidden="true" />
              {SATELLITE_NAMES[satellite]}
            </li>
          ))}
        </ul>
        <button
          type="button"
          role="switch"
          className="switch"
          aria-checked={on}
          aria-label={t.tracksTitle}
          onClick={onToggle}
        />
      </div>
      <p className="small tracks-note" role="status">
        {state.status === 'loading' ? (
          t.tracksLoading
        ) : state.status === 'error' ? (
          <>
            {t.tracksUnavailable}{' '}
            <button type="button" className="link-button" onClick={onRetry}>
              {t.retry}
            </button>
          </>
        ) : isToday ? (
          t.tracksToday
        ) : (
          t.tracksDay
        )}
      </p>
    </section>
  )
}
