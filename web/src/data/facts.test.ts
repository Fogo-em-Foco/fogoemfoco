import { expect, test } from 'vitest'
import { formatAge } from '../i18n/format'
import { computeFacts } from './facts'
import type { Hotspot } from './types'

function spot(frp: number, lat: number, properties: Partial<Hotspot['properties']> = {}, lon = 10): Hotspot {
  return {
    type: 'Feature',
    geometry: { type: 'Point', coordinates: [lon, lat] },
    properties: {
      frp,
      frpBand: 0,
      satellite: 'N20',
      dayNight: 'D',
      confidence: 'n',
      acquiredAt: '2026-12-22T21:54:00Z',
      ...properties,
    },
  } as Hotspot
}

test('facts are counted from the detections, with the same limits as the legend', () => {
  const facts = computeFacts([
    spot(4.9, -10, { dayNight: 'N' }),
    spot(5, 0, { satellite: 'N21', acquiredAt: '2026-12-22T03:10:00Z' }),
    spot(149.9, 20, { confidence: 'h' }),
    spot(150, -30, { confidence: 'l' }, -70),
  ])
  expect(facts).toEqual({
    total: 4,
    maxFrp: 150,
    medianFrp: (5 + 149.9) / 2,
    weakest: 1,
    strongest: 1,
    night: 1,
    highConfidence: 1,
    south: 2,
    west: 1,
    tropics: 3,
    busiestHour: { hour: 21, total: 3 },
    n20: 3,
    n21: 1,
  })
  expect(computeFacts([spot(9, 1), spot(1, 1), spot(100, 1)])?.medianFrp).toBe(9)
})

test('no detections, no facts', () => {
  expect(computeFacts([])).toBeNull()
})

test('age keeps the two largest units and never goes negative', () => {
  const minute = 60_000
  expect(formatAge(-minute)).toBeNull()
  expect(formatAge(59_000)).toBeNull()
  expect(formatAge(12 * minute)).toBe('12 min')
  expect(formatAge(60 * minute)).toBe('1 h')
  expect(formatAge(65 * minute)).toBe('1 h 5 min')
  expect(formatAge((2 * 1440 + 3 * 60 + 9) * minute)).toBe('2 d 3 h')
})
