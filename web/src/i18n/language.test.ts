import { expect, test } from 'vitest'
import { otherSite } from './language'

test('on the public site, the language switch goes to the other address, on the same day', () => {
  const portuguese = { host: 'fogoemfoco.ferds.dev', pathname: '/pt/20122026' }
  const english = { host: 'fireinfocus.ferds.dev', pathname: '/en/' }
  expect(otherSite('en', portuguese)).toBe('https://fireinfocus.ferds.dev/en/20122026')
  expect(otherSite('pt', english)).toBe('https://fogoemfoco.ferds.dev/pt/')
  expect(otherSite('pt', portuguese)).toBeNull()
})

test('on a preview or locally, both languages stay at the same address', () => {
  for (const host of ['localhost:5173', 'fogoemfoco.vercel.app']) {
    expect(otherSite('en', { host, pathname: '/pt/' })).toBeNull()
  }
})
