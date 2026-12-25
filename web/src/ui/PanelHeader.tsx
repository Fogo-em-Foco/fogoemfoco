import type { ReactNode } from 'react'

/** O mesmo cabeçalho em todos os painéis: título à esquerda; botão, data ou contagem à direita. */
export function PanelHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="panel-header">
      <h2>{title}</h2>
      {children}
    </header>
  )
}
