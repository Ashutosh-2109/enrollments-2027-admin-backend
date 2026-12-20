import { useEffect, useRef, type ReactNode } from 'react'
import { ArrowUpRight, X } from 'lucide-react'
import { Link } from 'react-router-dom'

export function Logo() {
  return (
    <Link to="/" aria-label="IEEE-CS dashboard" className="brand">
      <img src="/mark.svg" alt="" width="43" height="43" />
      <span>
        IEEE-CS<small>ADMIN PORTAL</small>
      </span>
    </Link>
  )
}
export function PageHeading({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="page-head">
      <h1>{title}</h1>
      {children}
    </div>
  )
}

interface DialogProps {
  title: string
  children: ReactNode
  onClose: () => void
}

export function Modal({ title, children, onClose, side = false }: DialogProps & { side?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog
      aria-label={title}
      className={side ? 'drawer' : 'modal'}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onClick={(e) => {
        if (e.target !== e.currentTarget) return
        const bounds = e.currentTarget.getBoundingClientRect()
        if (
          e.clientX < bounds.left ||
          e.clientX > bounds.right ||
          e.clientY < bounds.top ||
          e.clientY > bounds.bottom
        )
          onClose()
      }}
    >
      <div className="modal-title">
        <h2>{title}</h2>
        <button type="button" aria-label="Close dialog" className="icon-btn" onClick={onClose}>
          <X />
        </button>
      </div>
      <div className="modal-body">{children}</div>
    </dialog>
  )
}

export function Drawer(props: DialogProps) {
  return <Modal {...props} side />
}

export function Confirm({
  title,
  description,
  onClose,
  onConfirm,
  pending,
  error,
  confirmLabel = 'Delete',
}: {
  title: string
  description: string
  onClose: () => void
  onConfirm: () => void
  pending: boolean
  error?: string
  confirmLabel?: string
}) {
  return (
    <Modal
      title={title}
      onClose={() => {
        if (!pending) onClose()
      }}
    >
      <div className="form-stack">
        <p>{description}</p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div className="form-actions">
          <button type="button" className="btn" disabled={pending} onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className={'btn ' + (confirmLabel.toLowerCase().startsWith('delete') ? 'danger' : 'primary')}
            disabled={pending}
            onClick={onConfirm}
          >
            {pending ? 'Saving…' : confirmLabel}
          </button>
        </div>
      </div>
    </Modal>
  )
}

export function RoundBadge({ status }: { status: string }) {
  return (
    <span className={'badge status-' + status}>
      <i />
      {status}
    </span>
  )
}
export function AllLink({ to, label = 'View all' }: { to: string; label?: string }) {
  return (
    <Link className="all-link" to={to}>
      {label} <ArrowUpRight size={16} />
    </Link>
  )
}

export const roundName = (n: number) => 'Round ' + String(n).padStart(2, '0')

export function Album({ number }: { number: number }) {
  const idx = (number - 1) % 4
  return (
    <span className={'album album-' + idx} aria-hidden="true">
      <svg width="38" height="38" viewBox="0 0 38 38" fill="none" stroke="currentColor" strokeWidth="2">
        {idx === 0 && Array.from({ length: 8 }, (_, i) => <circle key={i} cx="13" cy="30" r={5 + i * 4} />)}
        {idx === 1 &&
          Array.from({ length: 14 }, (_, i) => (
            <path
              key={i}
              d="M10 19h22"
              transform={'rotate(' + (i * 360) / 14 + ' 19 19)'}
              strokeWidth="3.6"
            />
          ))}
        {idx === 2 &&
          Array.from({ length: 6 }, (_, i) => (
            <path
              key={i}
              d={'M-4 ' + (i * 7 - 8) + 'q11 -10 22 0t25 0'}
              transform="rotate(-30 19 19)"
              strokeWidth="3.4"
            />
          ))}
        {idx === 3 && <circle r="10" cx="19" cy="19" strokeWidth="9" />}
      </svg>
    </span>
  )
}
