import { formatEur } from '../format'
import { FILE_LABELS } from '../labels'
import type { FileAction, QueueSummary } from '../types'

type Props = {
  queues: QueueSummary[]
  active: FileAction
  onSelect: (file: FileAction) => void
}

export default function QueueTabs({ queues, active, onSelect }: Props) {
  return (
    <div className="co-tabs" role="tablist" aria-label="Files de travail">
      {queues.map((q) => (
        <button
          key={q.file}
          type="button"
          role="tab"
          aria-selected={q.file === active}
          className={`co-tab${q.file === active ? ' co-tab-active' : ''}`}
          onClick={() => onSelect(q.file)}
        >
          <span className="co-tab-label">{FILE_LABELS[q.file]}</span>
          <span className="co-tab-count data">{q.nb.toLocaleString('fr-FR')}</span>
          <span className="co-tab-sum data">{formatEur(q.montant_eur, true)}</span>
          {q.validation > 0 && (
            <span className="co-tab-flag">
              {q.validation.toLocaleString('fr-FR')} à valider par un humain
            </span>
          )}
        </button>
      ))}
    </div>
  )
}
