export const SITE_NAME = 'FOGO EM FOCO'

/** O nome do site no topo de cada painel. O leitor de tela já o ouve no título da página. */
export function Brand() {
  return (
    <p className="brand" aria-hidden="true">
      {SITE_NAME}
    </p>
  )
}
