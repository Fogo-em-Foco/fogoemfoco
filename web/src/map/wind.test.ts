import { expect, test } from 'vitest'
import { Pace, screenSpeed, speedColor, speedCover } from './wind'

test('the speed on screen is proportional to the wind, grows with the globe and has a limit up close', () => {
  const globe = (wind: number) => screenSpeed(wind, 4.89, 768)
  expect(globe(0)).toBe(0)
  expect(globe(10)).toBeCloseTo(11.4, 0)
  expect(globe(20)).toBeCloseTo(2 * globe(10))
  expect(screenSpeed(10, 10, 768)).toBeGreaterThan(globe(10))
  expect(screenSpeed(10, 5000, 768)).toBe(40)
})

test('the background only shows where the wind is strong, and stops at green: yellow and red are for detections', () => {
  expect([0, 15, 50, 160].map((kmh) => speedCover(kmh / 3.6))).toEqual([0, 0, 1, 1])
  const [red, green, blue] = speedColor(50 / 3.6)
  expect(red).toBe(0)
  expect(green).toBeGreaterThan(2 * blue)
  expect(speedColor(60)).toEqual([red, green, blue])
})

test('fewer lines only when the frames stay slow, however slow they are', () => {
  const after = (...runs: [gap: number, frames: number][]) => {
    const pace = new Pace(0)
    for (const [gap, frames] of runs) for (let frame = 0; frame < frames; frame++) pace.add(gap)
    return pace.level
  }
  expect(after([16, 400])).toBe(0)
  expect(after([16, 40], [60, 40], [16, 200])).toBe(0)
  expect(after([60, 80])).toBe(1)
  for (const gap of [150, 300, 700]) expect(after([gap, 400])).toBe(4)
})
