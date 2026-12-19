// Interface pieces shared by every inbox (list on the left, reading pane on the right).
import type { ReactNode } from 'react'

const TINTS = [
  ['#dce9f1', '#1f4f66'],
  ['#e5e0f3', '#4a3a7a'],
  ['#f3e3d6', '#7a4a22'],
  ['#dbefe2', '#24603b'],
  ['#f2dde2', '#7a2f43'],
  ['#e6e9d5', '#4f5a1f'],
]

function initials(name: string): string {
  const words = name.replace(/[^\p{L}\p{N} ]/gu, ' ').split(/\s+/).filter(Boolean)
  if (words.length === 0) return '?'
  return (words[0][0] + (words[1]?.[0] ?? '')).toUpperCase()
}

export function Avatar({ name, size = 32 }: { name: string; size?: number }) {
  let h = 0
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) >>> 0
  const [bg, ink] = TINTS[h % TINTS.length]
  return (
    <span
      className="avatar"
      aria-hidden="true"
      style={{ width: size, height: size, background: bg, color: ink, fontSize: size * 0.38 }}
    >
      {initials(name)}
    </span>
  )
}

export function Skeleton() {
  return (
    <div className="squelette" aria-label="Loading">
      {Array.from({ length: 7 }, (_, i) => (
        <div key={i} className="skeleton-row">
          <span className="sq sq-round" />
          <span className="sq-col">
            <span className="sq" style={{ width: '55%' }} />
            <span className="sq" style={{ width: '85%' }} />
          </span>
        </div>
      ))}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <p className="empty-title">{title}</p>
      {children && <p className="empty-text">{children}</p>}
    </div>
  )
}

type Row = {
  id: string
  name: string
  relativeTime?: string
  subject: string
  excerpt?: string | null
  labels?: ReactNode
  bold?: boolean
}

/** One inbox row, Front style. */
export function InboxRow({ l, active, onClick }: { l: Row; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      className={`row${active ? ' row-active' : ''}${l.bold ? ' row-bold' : ''}`}
      aria-current={active ? 'true' : undefined}
      onClick={onClick}
    >
      <Avatar name={l.name} />
      <span className="row-body">
        <span className="row-top">
          <span className="row-name">{l.name}</span>
          {l.relativeTime && <span className="row-when">{l.relativeTime}</span>}
        </span>
        <span className="row-subject">{l.subject}</span>
        {l.excerpt && <span className="row-excerpt">{l.excerpt}</span>}
        {l.labels && <span className="row-labels">{l.labels}</span>}
      </span>
    </button>
  )
}

/** List + reading pane. On a small screen, one or the other depending on whether an item is open. */
export function View({
  open,
  list,
  detail,
  onBack,
}: {
  open: boolean
  list: ReactNode
  detail: ReactNode
  onBack: () => void
}) {
  return (
    <div className={`view${open ? ' view-open' : ''}`}>
      <section className="pane-list">{list}</section>
      <section className="pane-detail">
        <button type="button" className="back" onClick={onBack}>
          Back to the list
        </button>
        {detail}
      </section>
    </div>
  )
}
