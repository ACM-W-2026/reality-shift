import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'

export function PuzzleHeading({ eyebrow, title, children }: { eyebrow: string; title: string; children: ReactNode }) {
  return <header className="puzzle-heading"><div className="eyebrow">{eyebrow}</div><h2>{title}</h2><p>{children}</p></header>
}
export function EvidenceCard({ index, title, children }: { index: string; title: string; children: ReactNode }) {
  return <article className="evidence-card"><span className="mono">{index}</span><h3>{title}</h3><p>{children}</p></article>
}
export function WorkspaceSurface({ children, label }: { children: ReactNode; label: string }) {
  return <section className="workspace-surface" aria-label={label}>{children}</section>
}
export function StateMessage({ title, children }: { title: string; children: ReactNode }) {
  return <div className="state-message"><span className="cross">✳</span><h3>{title}</h3><p>{children}</p></div>
}
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const closeRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    closeRef.current?.focus()
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
      if (event.key === 'Tab') {
        const dialog = closeRef.current?.closest('[role="dialog"]')
        const controls = Array.from(dialog?.querySelectorAll<HTMLElement>('button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])') ?? [])
        if (!controls.length) return
        const first = controls[0]; const last = controls[controls.length - 1]
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
      }
    }
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('keydown', onKey); previous?.focus() }
  }, [onClose])
  return <div className="dialog-backdrop" onClick={onClose}><section role="dialog" aria-modal="true" aria-label={title} className="dialog" onClick={e => e.stopPropagation()}><button ref={closeRef} className="dialog-close" onClick={onClose} aria-label="Close">×</button><div className="eyebrow">PROJECT MIRROR / SECURE CHANNEL</div><h2>{title}</h2>{children}</section></div>
}

export function SubmissionBar({ children }: { children: ReactNode }) { return <div className="submission-bar">{children}</div> }
export function ValidationFeedback({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'error' | 'success' }) { return <p className={`validation ${tone}`} role="status">{children}</p> }
export function AttemptIndicator({ remaining }: { remaining: number | null }) { return <span className="mono attempt">{remaining === null ? 'ATTEMPTS / —' : `ATTEMPTS REMAINING / ${remaining}`}</span> }
export function SelectionTile({ selected, onClick, children }: { selected: boolean; onClick: () => void; children: ReactNode }) { return <button type="button" className={`selection-tile ${selected ? 'selected' : ''}`} aria-pressed={selected} onClick={onClick}>{children}</button> }
export function DraggableCard({ children }: { children: ReactNode }) { return <div className="draggable-card">{children}</div> }
export function DataTable({ children, label }: { children: ReactNode; label: string }) { return <div className="table-scroll"><table aria-label={label}>{children}</table></div> }
export function CanvasContainer({ children, label }: { children: ReactNode; label: string }) { return <div className="canvas-container" role="region" aria-label={label}>{children}</div> }
export function Toolbar({ children, label }: { children: ReactNode; label: string }) { return <div className="toolbar" role="toolbar" aria-label={label}>{children}</div> }
