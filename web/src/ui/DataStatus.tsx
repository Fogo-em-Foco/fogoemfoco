import { useEffect, useState } from 'react'
import { isStale, STALE_AFTER_HOURS } from '../data/freshness'
import type { DataState } from '../data/useHotspots'
import { formatAge } from '../i18n/format'
import { useLanguage } from '../i18n/language'
import { CLOCKS } from './clock'

// Relógio de um minuto: o aviso de atraso aparece mesmo sem nova resposta da API.
const NOW_TICK_MS = 60_000

export function DataStatus({ data, hours }: { data: DataState; hours: number }) {
  const { t, format } = useLanguage()
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), NOW_TICK_MS)
    return () => window.clearInterval(timer)
  }, [])

  const last = data.status === 'ready' && data.meta.lastDetectionAt ? new Date(data.meta.lastDetectionAt) : null

  return (
    <section className="status">
      {data.status === 'loading' && <p className="status-total">{t.loading}</p>}
      {data.status === 'ready' &&
        (data.hotspots.length === 0 ? (
          <p className="status-total">{t.empty(hours)}</p>
        ) : (
          <p className="status-total">
            <strong>{format.integer(data.hotspots.length)}</strong> {t.totalSuffix(hours)}
          </p>
        ))}
      {last && (
        <p className="status-last">
          {t.lastUpdated(formatAge(now - last.getTime()) ?? t.underOneMinute)}
          <br />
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
            <strong>{t.unavailableTitle}</strong> {t.unavailable}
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
