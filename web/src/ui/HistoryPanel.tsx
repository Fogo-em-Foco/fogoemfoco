import { useState } from 'react'
import { dayMonth, fullDate, HISTORY_DAYS, lastCompleteDay, shiftDate } from '../data/history'
import type { HistoryDay, HistoryResponse } from '../data/types'

// Histórico diário (#10): dia civil de São Paulo, só dias completos guardados pelo job.
// "Detecções registradas no dia"; nunca focos confirmados, risco ou severidade.

// Fechado em telas estreitas e em telas baixas (celular deitado), onde cobriria a legenda.
const MOBILE_QUERY = '(max-width: 620px), (max-height: 500px)'
const TOP_STATES = 5

const number = new Intl.NumberFormat('pt-BR')

const STRIP_WIDTH = 220
const STRIP_HEIGHT = 32
const BAR_GAP = 1.5

type Slot = { date: string; day: HistoryDay | null }

/** Os 30 dias civis que terminam no último dia guardado; dia sem dado fica vazio, sem barra. */
function slots(days: HistoryDay[]): Slot[] {
  const byDate = new Map(days.map((day) => [day.date, day]))
  const last = days[days.length - 1].date
  return Array.from({ length: HISTORY_DAYS }, (_, index) => {
    const date = shiftDate(last, index - (HISTORY_DAYS - 1))
    return { date, day: byDate.get(date) ?? null }
  })
}

function initiallyOpen(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return true
  return !window.matchMedia(MOBILE_QUERY).matches
}

export function HistoryPanel({ history }: { history: HistoryResponse }) {
  // Aberto no desktop, fechado no celular; depois, vale o que a pessoa escolher.
  const [open, setOpen] = useState(initiallyOpen)

  const { days } = history
  const totals = days.map((day) => day.total_detections)
  const mean = Math.round(totals.reduce((sum, value) => sum + value, 0) / totals.length)
  const min = days.reduce((a, b) => (b.total_detections < a.total_detections ? b : a))
  const max = days.reduce((a, b) => (b.total_detections > a.total_detections ? b : a))
  // Mesmo dia do fallback: o último com is_complete === true.
  const last = lastCompleteDay(history) ?? days[days.length - 1]
  const ranking = Object.entries(last.by_state)
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, TOP_STATES)

  const strip = slots(days)
  const barWidth = (STRIP_WIDTH - BAR_GAP * (strip.length - 1)) / strip.length
  const peak = Math.max(...totals, 1)

  return (
    <details
      className="history"
      open={open}
      onToggle={(event) => setOpen((event.currentTarget as HTMLDetailsElement).open)}
    >
      <summary className="history-title">Últimos 30 dias · detecções registradas por dia</summary>

      <svg
        className="history-strip"
        width={STRIP_WIDTH}
        height={STRIP_HEIGHT}
        viewBox={`0 0 ${STRIP_WIDTH} ${STRIP_HEIGHT}`}
        aria-hidden="true"
        focusable="false"
      >
        {strip.map((slot, index) => {
          if (!slot.day) return null
          const height = Math.max(1, (slot.day.total_detections / peak) * STRIP_HEIGHT)
          return (
            <rect
              key={slot.date}
              x={index * (barWidth + BAR_GAP)}
              y={STRIP_HEIGHT - height}
              width={barWidth}
              height={height}
              rx={1}
            >
              <title>{`${dayMonth(slot.date)}: ${number.format(slot.day.total_detections)} detecções`}</title>
            </rect>
          )
        })}
      </svg>

      <table className="visually-hidden">
        <caption>Detecções registradas por dia nos últimos 30 dias (dia civil em São Paulo)</caption>
        <thead>
          <tr>
            <th scope="col">Dia</th>
            <th scope="col">Detecções</th>
          </tr>
        </thead>
        <tbody>
          {strip.map((slot) => (
            <tr key={slot.date}>
              <td>{fullDate(slot.date)}</td>
              <td>{slot.day ? number.format(slot.day.total_detections) : 'sem dado'}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <p className="history-line">
        {days.length < HISTORY_DAYS && `${days.length} ${days.length === 1 ? 'dia' : 'dias'} com dado · `}
        Média {number.format(mean)} · mín. {number.format(min.total_detections)} ({dayMonth(min.date)}) · máx.{' '}
        {number.format(max.total_detections)} ({dayMonth(max.date)})
      </p>
      <p className="history-line">
        Dia com mais detecções: {dayMonth(max.date)}, {number.format(max.total_detections)}
      </p>
      <p className="history-line">Estados com mais detecções em {dayMonth(last.date)}:</p>
      <ul className="history-ranking">
        {ranking.map(([state, count]) => (
          <li key={state}>
            <strong>{state}</strong> {number.format(count)}
          </li>
        ))}
      </ul>
      <p className="history-note">Dia civil em São Paulo; pode diferir da contagem das últimas 24 h.</p>
    </details>
  )
}

/** Linha do fallback dentro do aviso cinza da #8. */
export function FallbackLine({ day }: { day: HistoryDay }) {
  return (
    <p className="top-right-fallback">
      <strong>Último dia completo:</strong> {fullDate(day.date)}, {number.format(day.total_detections)} detecções
      registradas no dia (dado guardado, não ao vivo).
    </p>
  )
}
