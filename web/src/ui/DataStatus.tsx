import { useEffect, useState, type MouseEvent, type ReactNode } from 'react'
import { DAYS_SHOWN, pathForDay, shiftDay, type Selection } from '../data/day'
import { isStale, STALE_AFTER_HOURS } from '../data/freshness'
import type { DataState } from '../data/useHotspots'
import { formatAge } from '../i18n/format'
import { useLanguage } from '../i18n/language'
import { navigate } from '../navigation'
import { CLOCKS } from './clock'

// Relógio de um minuto: o aviso de atraso aparece mesmo sem nova resposta da API.
const NOW_TICK_MS = 60_000

type DataStatusProps = { selection: Selection; today: string; data: DataState; onRetry: () => void }

/** Troca de dia sem recarregar a página; com Ctrl, Cmd, Shift ou Alt, o navegador decide. */
function DayLink({ path, children }: { path: string; children: ReactNode }) {
  const go = (event: MouseEvent) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    navigate(path)
  }
  return (
    <a href={path} onClick={go}>
      {children}
    </a>
  )
}

export function DataStatus({ selection, today, data, onRetry }: DataStatusProps) {
  const { language, t, format } = useLanguage()
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), NOW_TICK_MS)
    return () => window.clearInterval(timer)
  }, [])

  if (selection.kind !== 'day') {
    const invalid = selection.kind === 'invalid'
    return (
      <section className="status">
        <div role="status">
          <p className="notice">
            <strong>{invalid ? t.invalidTitle : t.outOfRangeTitle}</strong>{' '}
            {invalid ? t.invalid : t.outOfRange(DAYS_SHOWN - 1)}{' '}
            <DayLink path={pathForDay(language, today, today)}>{t.viewToday}</DayLink>
          </p>
        </div>
      </section>
    )
  }

  const { isToday } = selection
  const day = format.day(selection.day)
  // A idade e o aviso de atraso só fazem sentido para o dia que ainda está chegando.
  const last = isToday && data.status === 'ready' && data.meta.lastDetectionAt ? new Date(data.meta.lastDetectionAt) : null

  return (
    <section className="status">
      {data.status === 'loading' && <p className="status-total">{t.loading(day)}</p>}
      {data.status === 'ready' &&
        (data.hotspots.length === 0 ? (
          <p className="status-total">
            {isToday ? t.emptyToday : t.emptyDay(day)}
            {/* O dia UTC vira às 21:00 no Brasil, e as primeiras detecções ainda demoram. */}
            {isToday && (
              <>
                {' '}
                <DayLink path={pathForDay(language, shiftDay(today, -1), today)}>{t.viewYesterday}</DayLink>
              </>
            )}
          </p>
        ) : (
          <p className="status-total">
            <strong>{format.integer(data.hotspots.length)}</strong> {isToday ? t.totalToday(day) : t.totalOnDay(day)}
          </p>
        ))}
      {last && (
        <p className="status-last">
          <span>{t.lastUpdated(formatAge(now - last.getTime()) ?? t.underOneMinute)}</span>{' '}
          <time dateTime={last.toISOString()}>
            {CLOCKS.map((zone) => `${zone.format.format(last)} ${zone.label}`).join(' · ')}
          </time>
        </p>
      )}

      {/* Sempre montado: aria-live só anuncia mudanças num nó que já existe. Um aviso por
          vez, com a falha na frente do atraso. */}
      <div role="status" aria-live="polite">
        {data.status === 'error' ? (
          <p className="notice">
            <strong>{t.unavailableTitle}</strong> {t.unavailable}{' '}
            <button type="button" className="link-button" onClick={onRetry}>
              {t.retry}
            </button>
          </p>
        ) : data.status === 'ready' && data.refreshFailed ? (
          // receivedAt só muda quando uma resposta boa chega: é a hora da última carga que deu certo.
          <p className="notice">
            <strong>{t.refreshFailedTitle}</strong> {t.refreshFailed(format.dateTime(new Date(data.receivedAt)))}
          </p>
        ) : last && isStale(last, now) ? (
          <p className="notice notice-stale">
            <strong>{t.staleTitle}</strong> {t.stale(STALE_AFTER_HOURS)}
          </p>
        ) : null}
      </div>
    </section>
  )
}
