import { expect, test } from 'vitest'
import { screenSpeed } from './wind'

test('stronger wind always runs faster on screen, a breeze visibly moves and calm air stands still', () => {
  expect(screenSpeed(0)).toBe(0)
  expect(screenSpeed(1)).toBeGreaterThanOrEqual(25)
  for (let speed = 1; speed < 60; speed++) expect(screenSpeed(speed + 1)).toBeGreaterThan(screenSpeed(speed))
  // O rastro mostra 0,8 s: mesmo num vento de furacão continua curto.
  expect(screenSpeed(33) * 0.8).toBeLessThan(130)
})
