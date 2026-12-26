import { useLanguage } from '../i18n/language'

/** O nome do site no topo de cada painel. O leitor de tela já o ouve no título da página. */
export function Brand() {
  const { t } = useLanguage()
  return (
    <p className="brand" aria-hidden="true">
      {t.siteName}
    </p>
  )
}
