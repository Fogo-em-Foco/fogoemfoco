import { useEffect, useRef } from 'react'
import { useLanguage } from '../i18n/language'
import { useReturnFocus } from './useReturnFocus'

/** Quem pede menos movimento ao sistema não vê o vento: o aviso diz por quê e como mudar isso. */
export function MotionNotice({ onClose }: { onClose: () => void }) {
  const { t } = useLanguage()
  const closeRef = useRef<HTMLButtonElement>(null)

  // O foco vai para o aviso e volta para o interruptor ao fechar.
  const cardRef = useRef<HTMLElement>(null)
  useReturnFocus(cardRef)
  useEffect(() => closeRef.current?.focus({ preventScroll: true }), [])

  // Na captura: um Esc fecha só o aviso, e não também o cartão da detecção.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      event.stopImmediatePropagation()
      onClose()
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [onClose])

  return (
    <section
      ref={cardRef}
      className="motion-notice"
      role="dialog"
      aria-labelledby="motion-title"
      aria-describedby="motion-text"
    >
      <header className="detail-header">
        <h2 id="motion-title">{t.motionTitle}</h2>
        <button type="button" ref={closeRef} className="icon-button" aria-label={t.motionClose} onClick={onClose}>
          ✕
        </button>
      </header>
      <p id="motion-text">{t.motionText}</p>
      <ul>
        {t.motionSteps.map(([device, step]) => (
          <li key={device}>
            <strong>{device}:</strong> {step}
          </li>
        ))}
      </ul>
    </section>
  )
}
