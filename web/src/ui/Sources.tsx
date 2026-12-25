import { useLanguage } from '../i18n/language'
import { PanelHeader } from './PanelHeader'

export function Sources() {
  const { t } = useLanguage()
  return (
    <section>
      <PanelHeader title={t.panels.sources} />
      <p className="small">{t.description}</p>
      <dl className="sources">
        {t.sources.map(([what, links]) => (
          <div key={what}>
            <dt>{what}</dt>
            <dd>
              {links.map(([name, href]) => (
                <a key={name} href={href} target="_blank" rel="noopener noreferrer">
                  {name}
                </a>
              ))}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
