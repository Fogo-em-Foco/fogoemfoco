import { useLanguage } from '../i18n/language'
import { Links } from './Links'
import { PANELS, type PanelId } from './panels'

type MenuProps = {
  panel: PanelId | null
  /** As camadas ligadas ganham uma bolinha, mesmo com o painel fechado. */
  active: Partial<Record<PanelId, boolean>>
  compact: boolean
  onPanel: (panel: PanelId | null) => void
}

/** A fileira de ícones. Um painel por vez; clicar no ícone aberto o fecha. */
export function Menu({ panel, active, compact, onPanel }: MenuProps) {
  const { t } = useLanguage()
  return (
    <nav className="menu" aria-label={t.menu}>
      {PANELS.map(({ id, icon }) => (
        <button
          key={id}
          type="button"
          className={active[id] ? 'menu-item menu-active' : 'menu-item'}
          data-panel={id}
          aria-expanded={id === panel}
          aria-controls={id === panel ? 'panel' : undefined}
          aria-label={t.panels[id]}
          onClick={() => onPanel(id === panel ? null : id)}
        >
          <svg className="line-icon" viewBox="0 0 24 24" width="21" height="21" aria-hidden="true">
            <path d={icon} />
          </svg>
          <span className="menu-name" aria-hidden="true">
            {t.panels[id]}
          </span>
        </button>
      ))}
      {!compact && <Links />}
    </nav>
  )
}
