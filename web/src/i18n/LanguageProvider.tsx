import { useCallback, useEffect, useMemo, type ReactNode } from 'react'
import { navigate, usePath } from '../navigation'
import { FORMATS } from './format'
import { LanguageContext, languageFromPath, pathFor } from './language'
import { STRINGS, type Language } from './strings'

export function LanguageProvider({ children }: { children: ReactNode }) {
  const language = languageFromPath(usePath())

  useEffect(() => {
    document.documentElement.lang = language === 'pt' ? 'pt-BR' : 'en'
    document.title = STRINGS[language].pageTitle
    const canonical = document.querySelector<HTMLLinkElement>('link[rel="canonical"]')
    if (canonical) canonical.href = new URL(`/${language}/`, canonical.href).href
  }, [language])

  // Troca só o idioma do endereço: o dia continua o mesmo.
  const setLanguage = useCallback((next: Language) => navigate(pathFor(next, window.location.pathname)), [])

  const value = useMemo(
    () => ({ language, t: STRINGS[language], format: FORMATS[language], setLanguage }),
    [language, setLanguage],
  )
  return <LanguageContext value={value}>{children}</LanguageContext>
}
