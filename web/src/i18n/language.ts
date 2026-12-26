import { createContext, useContext } from 'react'
import type { Format } from './format'
import type { Language, Strings } from './strings'

export type LanguageValue = {
  language: Language
  t: Strings
  format: Format
  setLanguage: (language: Language) => void
}

export const LanguageContext = createContext<LanguageValue | null>(null)

export function useLanguage(): LanguageValue {
  const value = useContext(LanguageContext)
  if (!value) throw new Error('useLanguage fora do LanguageProvider')
  return value
}

/** O idioma vem só da URL. Sem /pt no caminho, é inglês; o navegador nunca decide. */
export function languageFromPath(path: string): Language {
  return /^\/pt(\/|$)/.test(path) ? 'pt' : 'en'
}

/** Um endereço por idioma (DEC-046). O servidor tem a mesma tabela em api/app/main.py. */
const SITE_HOSTS: Record<Language, string> = { pt: 'fogoemfoco.ferds.dev', en: 'fireinfocus.ferds.dev' }

/** O endereço oficial da página inicial de um idioma. */
export function homeFor(language: Language): string {
  return `https://${SITE_HOSTS[language]}/${language}/`
}

/**
 * Para onde o botão de idioma leva, no mesmo dia. No site público é o outro endereço; no endereço de
 * teste e no computador, os dois idiomas ficam no mesmo lugar e volta null.
 */
export function otherSite(language: Language, { host, pathname }: { host: string; pathname: string }): string | null {
  if (host === SITE_HOSTS[language] || !Object.values(SITE_HOSTS).includes(host)) return null
  return `https://${SITE_HOSTS[language]}${pathFor(language, pathname)}`
}

/** Mesma página em outro idioma: troca só o primeiro pedaço do caminho. */
export function pathFor(language: Language, path: string): string {
  return `/${language}/${path.replace(/^\/(en|pt)(?=\/|$)/, '').replace(/^\/+/, '')}`
}
