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

/** O minuto atual. */
function useNow() {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), NOW_TICK_MS)
    return () => window.clearInterval(timer)
  }, [])
  return now
}

/** A idade e o aviso de atraso só fazem sentido para o dia que ainda está chegando. */
const lastDetection = (selection: Selection, data: DataState) =>
  selection.kind === 'day' && selection.isToday && data.status === 'ready' && data.meta.lastDetectionAt
    ? new Date(data.meta.lastDetectionAt)
    : null

/** O total do dia. O que há de errado com os dados fica em DataNotice. */
export function DataStatus({ selection, today, data }: Omit<DataStatusProps, 'onRetry'>) {
  const { language, t, format } = useLanguage()
  const now = useNow()
  if (selection.kind !== 'day' || data.status === 'error') return null

  const { isToday } = selection
  const day = format.day(selection.day)
  const last = lastDetection(selection, data)
  return (
    <section className="status">
      {data.status === 'loading' ? (
        <p className="status-total">{t.loading(day)}</p>
      ) : data.hotspots.length === 0 ? (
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
      )}
      {last && (
        <p className="status-last">
          <span>{t.lastUpdated(formatAge(now - last.getTime()) ?? t.underOneMinute)}</span>{' '}
          <time dateTime={last.toISOString()}>
            {CLOCKS.map((zone) => `${zone.format.format(last)} ${zone.label}`).join(' · ')}
          </time>
        </p>
      )}
    </section>
  )
}

/** Data errada, falha ou atraso: à vista com qualquer painel, ou nenhum. Sempre montado, porque
    aria-live só anuncia mudanças num nó que já existe. Um aviso por vez, com a falha na frente. */
export function DataNotice({ selection, today, data, onRetry }: DataStatusProps) {
  const { language, t, format } = useLanguage()
  const now = useNow()
  const last = lastDetection(selection, data)

  function content() {
    if (selection.kind !== 'day') {
      const invalid = selection.kind === 'invalid'
      return (
        <p className="notice">
          <strong>{invalid ? t.invalidTitle : t.outOfRangeTitle}</strong>{' '}
          {invalid ? t.invalid : t.outOfRange(DAYS_SHOWN - 1)}{' '}
          <DayLink path={pathForDay(language, today, today)}>{t.viewToday}</DayLink>
        </p>
      )
    }
    if (data.status === 'error') {
      return (
        <p className="notice">
          <strong>{t.unavailableTitle}</strong> {t.unavailable}{' '}
          <button type="button" className="link-button" onClick={onRetry}>
            {t.retry}
          </button>
        </p>
      )
    }
    if (data.status === 'ready' && data.refreshFailed) {
      // receivedAt só muda quando uma resposta boa chega: é a hora da última carga que deu certo.
      return (
        <p className="notice">
          <strong>{t.refreshFailedTitle}</strong> {t.refreshFailed(format.dateTime(new Date(data.receivedAt)))}
        </p>
      )
    }
    if (last && isStale(last, now)) {
      return (
        <p className="notice notice-stale">
          <strong>{t.staleTitle}</strong> {t.stale(STALE_AFTER_HOURS)}
        </p>
      )
    }
    return null
  }

  return (
    <div className="data-notice" role="status" aria-live="polite">
      {content()}
    </div>
  )
}
