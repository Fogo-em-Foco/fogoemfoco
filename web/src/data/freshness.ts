// Idade do dado: conta a partir de quando o satélite registrou a última detecção
// (meta.lastDetectionAt), nunca de quando a resposta chegou ao navegador.
export const STALE_AFTER_HOURS = 3

const TIME_ZONE = 'America/Sao_Paulo'

const dayKey = new Intl.DateTimeFormat('en-CA', {
  timeZone: TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

const dayMonth = new Intl.DateTimeFormat('pt-BR', {
  timeZone: TIME_ZONE,
  day: '2-digit',
  month: '2-digit',
})

const clock = new Intl.DateTimeFormat('pt-BR', {
  timeZone: TIME_ZONE,
  hour: '2-digit',
  minute: '2-digit',
})

export function isStale(lastDetection: Date, now: number): boolean {
  return now - lastDetection.getTime() > STALE_AFTER_HOURS * 3_600_000
}

export function isSameDayInSaoPaulo(a: Date, b: Date): boolean {
  return dayKey.format(a) === dayKey.format(b)
}

export function formatClock(date: Date): string {
  return clock.format(date)
}

/** "Última detecção às 09:10" se for de hoje; "Última detecção: 18/12 às 21:10" se não. */
export function lastDetectionLabel(lastDetection: Date, now: number): string {
  const time = clock.format(lastDetection)
  if (isSameDayInSaoPaulo(lastDetection, new Date(now))) return `Última detecção às ${time}`
  return `Última detecção: ${dayMonth.format(lastDetection)} às ${time}`
}

/** Horário de uma carga: "às 14:35" se for de hoje; "em 20/12 às 23:50" se não. */
export function loadedAtLabel(loadedAt: Date, now: number): string {
  const time = clock.format(loadedAt)
  if (isSameDayInSaoPaulo(loadedAt, new Date(now))) return `às ${time}`
  return `em ${dayMonth.format(loadedAt)} às ${time}`
}
