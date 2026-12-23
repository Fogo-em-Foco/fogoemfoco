/** Resposta de /api/vento: as duas componentes em bytes, de 90 N a 90 S e de 0 a 359 L, grau a grau. */
export type WindResponse = { time: string; step: number; wind: string }

/** Vento a 10 m: para leste e para norte, em passos de ``step`` m/s. */
export type WindField = { time: string; step: number; east: Int8Array; north: Int8Array }

const COLUMNS = 360
const ROWS = 181
const POINTS = COLUMNS * ROWS
const HOUR_MS = 3_600_000
/** Num dia passado vale um horário só, que a tela escreve. */
const PAST_HOUR = 'T12'

export function decodeWind({ time, step, wind }: WindResponse): WindField {
  const bytes = Int8Array.from(atob(wind), (char) => char.charCodeAt(0))
  if (bytes.length !== 2 * POINTS || !(step > 0) || Number.isNaN(Date.parse(time))) throw new Error('vento em formato inesperado')
  return { time, step, east: bytes.subarray(0, POINTS), north: bytes.subarray(POINTS) }
}

/** A hora UTC a pedir: a atual, ou a fixa de um dia passado ("2026-12-23T17"). */
export const windHour = (day: string, isToday: boolean, now: number): string =>
  isToday ? new Date(now).toISOString().slice(0, 13) : day + PAST_HOUR

/** Por quanto tempo o vento de uma hora ainda serve para agora, se o da hora nova não chegar. */
export function coversNow({ time }: WindField, now: number): boolean {
  const age = now - Date.parse(time)
  return age > -HOUR_MS && age < 3 * HOUR_MS
}

/** Vento num ponto qualquer, entre os quatro pontos da grade em volta, em m/s. */
export function windAt({ east, north, step }: WindField, longitude: number, latitude: number): [number, number] {
  const x = ((longitude % 360) + 360) % 360
  const y = Math.min(ROWS - 1, Math.max(0, 90 - latitude))
  const column = Math.floor(x) % COLUMNS
  const row = Math.min(ROWS - 2, Math.floor(y))
  const right = x - Math.floor(x)
  const down = y - row
  const next = (column + 1) % COLUMNS
  const top = row * COLUMNS
  const bottom = top + COLUMNS
  const mix = (values: Int8Array) =>
    ((values[top + column] * (1 - right) + values[top + next] * right) * (1 - down) +
      (values[bottom + column] * (1 - right) + values[bottom + next] * right) * down) *
    step
  return [mix(east), mix(north)]
}
