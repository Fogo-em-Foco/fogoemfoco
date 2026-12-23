import { expect, test } from 'vitest'
import { coversNow, decodeWind, windAt, windHour, type WindResponse } from './wind'

const COLUMNS = 360
const ROWS = 181

/** Cada componente sai de uma função da linha (90 N = 0) e da coluna (longitude). */
function response(east: (row: number, column: number) => number, north: typeof east): WindResponse {
  const bytes = new Int8Array(2 * COLUMNS * ROWS)
  for (let row = 0; row < ROWS; row++) {
    for (let column = 0; column < COLUMNS; column++) {
      bytes[row * COLUMNS + column] = east(row, column)
      bytes[(ROWS + row) * COLUMNS + column] = north(row, column)
    }
  }
  const text = Array.from(new Uint8Array(bytes.buffer), (byte) => String.fromCharCode(byte)).join('')
  return { time: '2026-12-23T17:00:00Z', step: 0.5, wind: btoa(text) }
}

test('the wind at a place comes from the four grid points around it', () => {
  // Leste: a latitude. Norte: 40 só na coluna de 359° (1° O).
  const field = decodeWind(response((row) => 90 - row, (_, column) => (column === 359 ? -40 : 0)))
  expect(windAt(field, -47, 12)).toEqual([6, 0])
  expect(windAt(field, 100, -33.5)[0]).toBeCloseTo(-16.75)
  // Pela emenda de 359° para 0°, e com a longitude passando de ±180°.
  expect(windAt(field, -1, 0)[1]).toBe(-20)
  expect(windAt(field, -0.25, 0)[1]).toBeCloseTo(-5)
  expect(windAt(field, 359 + 720, 0)[1]).toBe(-20)
  expect(windAt(field, 0, 90)).toEqual([45, 0])
  expect(windAt(field, 0, -90)).toEqual([-45, 0])
})

test('an answer in another format is refused, not drawn', () => {
  const good = response(() => 1, () => 1)
  for (const bad of [{ wind: good.wind.slice(0, 400) }, { step: 0 }, { time: 'x' }]) {
    expect(() => decodeWind({ ...good, ...bad })).toThrow()
  }
})

test('today asks for the current hour and a past day for noon', () => {
  const now = Date.parse('2026-12-23T17:59:59Z')
  expect(windHour('2026-12-23', true, now)).toBe('2026-12-23T17')
  expect(windHour('2026-12-20', false, now)).toBe('2026-12-20T12')
  const field = decodeWind(response(() => 1, () => 1))
  expect(coversNow(field, now)).toBe(true)
  expect(coversNow(field, Date.parse('2026-12-23T19:59:00Z'))).toBe(true)
  expect(coversNow(field, Date.parse('2026-12-23T20:00:00Z'))).toBe(false)
  expect(coversNow(field, Date.parse('2026-12-23T12:00:00Z'))).toBe(false)
})
