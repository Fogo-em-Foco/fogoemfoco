export function Switch({ on, label, onToggle }: { on: boolean; label: string; onToggle: () => void }) {
  return (
    <button type="button" role="switch" className="switch" aria-checked={on} aria-label={label} onClick={onToggle} />
  )
}
