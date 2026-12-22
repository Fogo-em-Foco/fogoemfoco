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

/** Mesma página em outro idioma: troca só o primeiro pedaço do caminho. */
export function pathFor(language: Language, path: string): string {
  return `/${language}/${path.replace(/^\/(en|pt)(?=\/|$)/, '').replace(/^\/+/, '')}`
}
