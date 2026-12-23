import { useEffect, useRef, type MouseEvent, useState } from 'react'
import type { Selection } from '../data/day'
import type { DataState } from '../data/useHotspots'
import { pathFor, useLanguage } from '../i18n/language'
import type { Language } from '../i18n/strings'
import { Clocks } from './Clocks'
import { DataFact, type FactsTab } from './DataFact'
import { DataStatus } from './DataStatus'
import { Legend } from './Legend'
import { Timeline } from './Timeline'
import { Tracks, type TracksProps } from './Tracks'
import { Wind, type WindProps } from './Wind'

// Na tela, só a sigla; o leitor de tela ouve o nome completo, escrito no próprio idioma.
const LANGUAGES: { code: Language; tag: string; name: string }[] = [
  { code: 'pt', tag: 'pt-BR', name: 'Português' },
  { code: 'en', tag: 'en', name: 'English' },
]

const GITHUB_ICON =
  'M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z'
const LINKEDIN_ICON =
  'M0 1.146C0 .513.526 0 1.175 0h13.65C15.474 0 16 .513 16 1.146v13.708c0 .633-.526 1.146-1.175 1.146H1.175C.526 16 0 15.487 0 14.854V1.146Zm4.943 12.248V6.169H2.542v7.225h2.401Zm-1.2-8.212c.837 0 1.358-.554 1.358-1.248-.015-.709-.52-1.248-1.342-1.248-.822 0-1.359.54-1.359 1.248 0 .694.521 1.248 1.327 1.248h.016Zm4.908 8.212V9.359c0-.216.016-.432.08-.586.173-.431.568-.878 1.232-.878.869 0 1.216.662 1.216 1.634v3.865h2.401V9.25c0-2.22-1.184-3.252-2.764-3.252-1.274 0-1.845.7-2.165 1.193v.025h-.016l.016-.025V6.169h-2.4c.03.678 0 7.225 0 7.225h2.4Z'

function LanguageSwitch() {
  const { language, t, setLanguage } = useLanguage()

  function choose(event: MouseEvent, code: Language) {
    // Abrir em outra aba continua funcionando como em qualquer link.
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    setLanguage(code)
  }

  return (
    <nav className="languages" aria-label={t.chooseLanguage}>
      {LANGUAGES.map(({ code, tag, name }) => (
        <a
          key={code}
          href={pathFor(code, window.location.pathname)}
          lang={tag}
          aria-label={name}
          hrefLang={tag}
          aria-current={code === language ? 'true' : undefined}
          onClick={(event) => choose(event, code)}
        >
          {code.toUpperCase()}
        </a>
      ))}
    </nav>
  )
}

function SocialLink({ href, label, icon, name }: { href: string; label: string; icon: string; name: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" aria-label={label}>
      <svg viewBox="0 0 16 16" width="16" height="16" fill="currentColor" aria-hidden="true">
        <path d={icon} />
      </svg>
      {name}
    </a>
  )
}

type SidebarProps = {
  selection: Selection
  today: string
  data: DataState
  onRetry: () => void
  tracks: TracksProps
  wind: WindProps
  open: boolean
  onToggle: () => void
}

/** O painel completo e o cartão que fica no lugar dele quando fechado: nome, total e avisos.
    Os dois existem sempre, para a troca deslizar; o que não vale fica com visibility: hidden,
    fora do teclado e do leitor de tela. */
export function Sidebar({ selection, today, data, onRetry, tracks, wind, open, onToggle }: SidebarProps) {
  const { t } = useLanguage()
  const openRef = useRef<HTMLButtonElement>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  const toggledRef = useRef(false)
  // Aqui, e não no cartão: trocar de dia mantém a aba aberta.
  const [factsTab, setFactsTab] = useState<FactsTab>('facts')

  const status = <DataStatus selection={selection} today={today} data={data} onRetry={onRetry} />

  function toggle() {
    toggledRef.current = true
    onToggle()
  }

  // O botão clicado some: o foco passa para o que ficou no lugar dele.
  useEffect(() => {
    if (!toggledRef.current) return
    toggledRef.current = false
    const button = open ? closeRef.current : openRef.current
    button?.focus({ preventScroll: true })
  }, [open])

  return (
    <>
      <aside className={open ? 'card card-hidden' : 'card'}>
        <header className="card-header">
          <h1 className="brand">FOGO EM FOCO</h1>
          <button
            type="button"
            ref={openRef}
            className="icon-button"
            aria-expanded={false}
            aria-controls="sidebar"
            aria-label={t.openPanel}
            onClick={toggle}
          >
            ☰
          </button>
        </header>
        {status}
      </aside>

      <aside id="sidebar" className={open ? 'sidebar' : 'sidebar sidebar-hidden'}>
        <div className="sidebar-top">
          <header className="sidebar-header">
            <h1 className="brand">FOGO EM FOCO</h1>
            <p className="small description">
              {t.description} ·{' '}
              <a href="https://firms.modaps.eosdis.nasa.gov/" target="_blank" rel="noopener noreferrer">
                NASA FIRMS
              </a>
            </p>
            <button
              type="button"
              ref={closeRef}
              className="icon-button"
              aria-expanded={true}
              aria-controls="sidebar"
              aria-label={t.closePanel}
              onClick={toggle}
            >
              ✕
            </button>
          </header>
          <Clocks />
          {status}
        </div>
        <div className="sidebar-body">
          <Timeline selection={selection} today={today} />
          <Legend />
          <div className="layers">
            <Tracks {...tracks} />
            <Wind {...wind} />
          </div>
          {selection.kind === 'day' && data.status === 'ready' && (
            <DataFact
              hotspots={data.hotspots}
              meta={data.meta}
              day={selection.day}
              isToday={selection.isToday}
              tab={factsTab}
              onTab={setFactsTab}
            />
          )}
        </div>
        <footer className="sidebar-footer">
          <div className="social">
            <LanguageSwitch />
            <SocialLink
              href="https://github.com/Fogo-em-Foco/fogoemfoco"
              label={t.projectGithub}
              icon={GITHUB_ICON}
              name="GitHub"
            />
            <SocialLink
              href="https://www.linkedin.com/in/pedroferds/"
              label={t.authorLinkedin}
              icon={LINKEDIN_ICON}
              name="LinkedIn"
            />
          </div>
          <p className="small">{t.disclaimer}</p>
        </footer>
      </aside>
    </>
  )
}
