import { expect, test } from 'vitest'
import { pathBetween, positionAt, type TracksResponse } from './tracks'

const START = Date.parse('2026-12-23T00:00:00Z')
const MINUTE = 60_000
const wrap = (longitude: number) => ((((longitude + 180) % 360) + 360) % 360) - 180
// N20 anda 4° por minuto no equador e cruza ±180°; N21 passa por cima do polo.
const response: TracksResponse = {
  date: '2026-12-23',
  start: '2026-12-23T00:00:00Z',
  stepSeconds: 60,
  tracks: {
    N20: Array.from({ length: 121 }, (_, minute) => [wrap(170 + 4 * minute), 0]),
    N21: Array.from({ length: 121 }, (_, minute) => (minute < 60 ? [10, 88] : [-170, 88])),
  },
}

test('the position moves between the calculated minutes, across 180° and the pole', () => {
  expect(positionAt(response, 'N20', START + 0.5 * MINUTE)[0]).toBeCloseTo(172, 5)
  const [longitude, latitude] = positionAt(response, 'N20', START + 2.5 * MINUTE)
  expect(Math.abs(longitude)).toBeCloseTo(180, 5)
  expect(latitude).toBeCloseTo(0, 5)
  expect(positionAt(response, 'N21', START + 59.5 * MINUTE)[1]).toBeCloseTo(90, 5)
  // Fora do intervalo, para na ponta em vez de sair do mundo.
  expect(positionAt(response, 'N20', START - MINUTE)[0]).toBeCloseTo(170, 5)
  expect(positionAt(response, 'N20', START + 999 * MINUTE)[0]).toBeCloseTo(wrap(170 + 480), 5)
})

test('the path is continuous, ends at the satellite and keeps its old points when time passes', () => {
  const now = START + 100.4 * MINUTE
  const pieces = pathBetween(response, 'N20', START + 5.3 * MINUTE, now)
  expect(pieces).toHaveLength(4)
  for (const piece of pieces) {
    for (let i = 1; i < piece.length; i++) expect(Math.abs(piece[i][0] - piece[i - 1][0])).toBeLessThan(2)
  }
  for (let i = 1; i < pieces.length; i++) {
    expect(wrap(pieces[i][0][0])).toBeCloseTo(wrap(pieces[i - 1].at(-1)![0]), 5)
  }
  expect(wrap(pieces.at(-1)!.at(-1)![0])).toBeCloseTo(positionAt(response, 'N20', now)[0], 5)
  // Um segundo depois, só as duas pontas mudam: a linha não treme.
  const later = pathBetween(response, 'N20', START + 5.3 * MINUTE + 1000, now + 1000)
  expect(later[1]).toEqual(pieces[1])
  expect(later[3].slice(0, -1)).toEqual(pieces[3].slice(0, -1))
})
