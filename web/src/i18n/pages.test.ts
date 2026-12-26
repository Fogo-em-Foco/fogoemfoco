// @vitest-environment jsdom
import { expect, test } from 'vitest'
import english from '../../en/index.html?raw'
import portuguese from '../../pt/index.html?raw'
import { STRINGS } from './strings'

test.each([
  ['en', english],
  ['pt', portuguese],
] as const)('the %s page has one title and one description everywhere', (language, html) => {
  const page = new DOMParser().parseFromString(html, 'text/html')
  const meta = (key: string) => page.querySelector(`meta[name="${key}"], meta[property="${key}"]`)?.getAttribute('content')
  expect(page.title).toBe(STRINGS[language].pageTitle)
  expect(meta('og:title')).toBe(page.title)
  expect(meta('description')).toBe(STRINGS[language].about[0])
  expect(meta('og:description')).toBe(meta('description'))
  expect(page.querySelector('.intro p')?.textContent).toBe(meta('description'))
})
