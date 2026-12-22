import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { FORMATS } from './format'
import { LanguageContext, languageFromPath, pathFor } from './language'
import { STRINGS, type Language } from './strings'

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setCurrent] = useState<Language>(() => languageFromPath(window.location.pathname))

  // Voltar e avançar do navegador também trocam o idioma.
  useEffect(() => {
    const sync = () => setCurrent(languageFromPath(window.location.pathname))
    window.addEventListener('popstate', sync)
    return () => window.removeEventListener('popstate', sync)
  }, [])

  useEffect(() => {
    document.documentElement.lang = language === 'pt' ? 'pt-BR' : 'en'
    document.title = STRINGS[language].pageTitle
    const canonical = document.querySelector<HTMLLinkElement>('link[rel="canonical"]')
    if (canonical) canonical.href = new URL(`/${language}/`, canonical.href).href
  }, [language])

  const setLanguage = useCallback((next: Language) => {
    const path = pathFor(next, window.location.pathname)
    if (path !== window.location.pathname) window.history.pushState(null, '', path)
    setCurrent(next)
  }, [])

  const value = useMemo(
    () => ({ language, t: STRINGS[language], format: FORMATS[language], setLanguage }),
    [language, setLanguage],
  )
  return <LanguageContext value={value}>{children}</LanguageContext>
}
