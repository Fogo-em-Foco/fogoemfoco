import type { Satellite } from './types'

/** Resposta de /api/trajetorias: ``[longitude, latitude]`` a cada ``stepSeconds``, desde ``start``. */
export type TracksResponse = {
  date: string
  start: string
  stepSeconds: number
  tracks: Record<Satellite, [number, number][]>
}

export type Position = [longitude: number, latitude: number]

/** Tons frios: os quentes são das faixas de FRP. */
export const TRACK_COLORS: Record<Satellite, string> = { N20: '#8fe3ff', N21: '#c9b2ff' }

/** Uma volta do NOAA-20 e do NOAA-21. */
export const ORBIT_MS = 101.4 * 60_000

// Curva suave também perto dos polos, onde a longitude muda depressa.
const DRAW_MS = 20_000
// O Mapbox descarta uma linha que dá muitas voltas na Terra: ela vai em trechos.
const PIECE_MS = 30 * 60_000

/** Se a resposta alcança a volta que termina em ``now``. */
export function coversOrbit({ start, stepSeconds, tracks }: TracksResponse, now: number): boolean {
  const first = Date.parse(start)
  return now - ORBIT_MS >= first && now <= first + (tracks.N20.length - 1) * stepSeconds * 1000
}

const RADIANS = Math.PI / 180

/** Onde o satélite estava em ``time``, entre dois minutos calculados pelo servidor. */
export function positionAt({ start, stepSeconds, tracks }: TracksResponse, satellite: Satellite, time: number): Position {
  const track = tracks[satellite]
  const place = Math.min(track.length - 1, Math.max(0, (time - Date.parse(start)) / (stepSeconds * 1000)))
  const index = Math.min(track.length - 2, Math.floor(place))
  const share = place - index
  // Pela corda entre os dois pontos da esfera: em graus, a conta quebraria nos polos e em ±180°.
  const vector = ([longitude, latitude]: Position) => [
    Math.cos(latitude * RADIANS) * Math.cos(longitude * RADIANS),
    Math.cos(latitude * RADIANS) * Math.sin(longitude * RADIANS),
    Math.sin(latitude * RADIANS),
  ]
  const from = vector(track[index])
  const to = vector(track[index + 1])
  const [x, y, z] = from.map((value, axis) => value + (to[axis] - value) * share)
  return [Math.atan2(y, x) / RADIANS, Math.atan2(z, Math.hypot(x, y)) / RADIANS]
}

/** O caminho entre dois horários, em trechos contínuos. Os cortes ficam em horários fixos, e não
    a partir de ``from``: assim a linha não treme quando a janela anda. */
export function pathBetween(tracks: TracksResponse, satellite: Satellite, from: number, to: number): Position[][] {
  const pieces: Position[][] = []
  for (let start = from; start < to; ) {
    const end = Math.min(to, (Math.floor(start / PIECE_MS) + 1) * PIECE_MS)
    const piece: Position[] = []
    for (let time = start; ; time = Math.min(end, (Math.floor(time / DRAW_MS) + 1) * DRAW_MS)) {
      const [longitude, latitude] = positionAt(tracks, satellite, time)
      const previous = piece.at(-1)?.[0] ?? longitude
      // Ao cruzar ±180°, segue contando em vez de voltar pelo outro lado do mundo.
      piece.push([longitude + 360 * Math.round((previous - longitude) / 360), latitude])
      if (time >= end) break
    }
    pieces.push(piece)
    start = end
  }
  return pieces
}
