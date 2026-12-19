// Customer file: search on the left (phone, name, brand, town, SIRET), the whole account on the right.
// Same layout as the other inboxes (View): each pane scrolls on its own.
import { useEffect, useRef, useState } from 'react'
import { get } from '../api'
import { formatShortDate, formatEur } from '../format'
import { QUEUE_LABELS, label } from '../labels'
import { navigate } from '../router'
import type { ClientSummary, ClientSheet } from '../types'
import { InboxRow, Skeleton, Empty, View } from '../ui'
import './clients.css'

export default function ClientsPage({ clientId }: { clientId?: string }) {
  const [q, setQ] = useState('')
  const [results, setResults] = useState<ClientSummary[] | null>(null)
  const [searching, setSearching] = useState(false)
  const [sheet, setSheet] = useState<ClientSheet | null>(null)
  const [error, setError] = useState<string | null>(null)
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => {
    window.clearTimeout(timer.current)
    const query = q.trim()
    if (query.length < 2) {
      setResults(null)
      setSearching(false)
      return
    }
    setSearching(true)
    timer.current = window.setTimeout(() => {
      get<ClientSummary[]>(`/api/clients/search?q=${encodeURIComponent(query)}&limit=20`)
        .then((r) => setResults(r))
        .catch((e: Error) => setError(e.message))
        .finally(() => setSearching(false))
    }, 250)
    return () => window.clearTimeout(timer.current)
  }, [q])

  useEffect(() => {
    setSheet(null)
    setError(null)
    if (!clientId) return
    get<ClientSheet>(`/api/clients/${encodeURIComponent(clientId)}`)
      .then(setSheet)
      .catch((e: Error) => setError(e.message))
  }, [clientId])

  const openIt = (id: string) => navigate(`/clients/${encodeURIComponent(id)}`)

  return (
    <View
      open={Boolean(clientId)}
      onBack={() => navigate('/clients')}
      list={
        <>
          <header className="list-head">
            <h1>Customer file</h1>
            <input
              className="cl-input"
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Phone, name, brand, town or SIRET"
              aria-label="Find a customer"
              autoComplete="off"
              autoFocus
            />
            <p className="list-sub">Paris (Sellsy, Sage) and Lyon (EBP) together.</p>
          </header>
          {q.trim().length < 2 ? (
            <Empty title="Find a customer">
              Type at least two characters: a phone number in any format, a restaurant name, a brand, a town or a
              SIRET.
            </Empty>
          ) : searching && !results ? (
            <Skeleton />
          ) : results && results.length === 0 ? (
            <Empty title="No customer matches">Try a shorter name, or the phone number.</Empty>
          ) : (
            <div className="list">
              {results?.map((c) => (
                <InboxRow
                  key={c.id}
                  active={c.id === clientId}
                  onClick={() => openIt(c.id)}
                  l={{
                    id: c.id,
                    name: c.name,
                    subject: [c.city, c.site].filter(Boolean).join(' · '),
                    excerpt: [c.phone, c.chain && c.chain !== c.name ? c.chain : null]
                      .filter(Boolean)
                      .join(' · '),
                  }}
                />
              ))}
            </div>
          )}
        </>
      }
      detail={
        !clientId ? (
          <Empty title="No customer open">Search on the left, then pick a customer to see the whole file.</Empty>
        ) : error ? (
          <Empty title="This customer file could not be loaded">{error}</Empty>
        ) : !sheet ? (
          <Skeleton />
        ) : (
          <CustomerSheet s={sheet} />
        )
      }
    />
  )
}

function CustomerSheet({ s }: { s: ClientSheet }) {
  const c = s.client
  return (
    <div className="thread">
      <header className="thread-head">
        <div className="thread-titles">
          <h1>{c.name}</h1>
          <p className="thread-sub">
            {c.chain && c.chain !== c.name && <span>{c.chain}</span>}
            {c.city && <span>{c.city}</span>}
            <span className="tag">{c.site}</span>
            {c.phone && <a href={`tel:${c.phone.replace(/\s/g, '')}`}>{c.phone}</a>}
            {c.email && <span>{c.email}</span>}
            {c.siret && <span className="cl-data">SIRET {c.siret}</span>}
          </p>
        </div>
      </header>

      <div className="thread-body">
        <FileBlocks s={s} />
      </div>
    </div>
  )
}

/** The content of the file (without header): reused as is under a call-back card. */
export function FileBlocks({ s }: { s: ClientSheet }) {
  const c = s.client
  const activeContracts = s.contracts.filter((x) => x.status === 'actif')
  const toCheck = s.leak_checks.filter((x) => x.status === 'overdue' || x.status === 'never').length
  return (
    <>
        {c.other_accounts.length > 0 && (
          <p className="cl-alert">Same SIRET as {c.other_accounts.join(', ')} (duplicate account).</p>
        )}

        <div className="cl-grid">
          <Block title="Upcoming visits">
            {s.upcoming_visits.length === 0 ? (
              <p className="cl-muted">No visit planned.</p>
            ) : (
              <ul className="cl-list">
                {s.upcoming_visits.map((x) => (
                  <li key={x.visit_id}>
                    <strong>
                      {formatShortDate(x.date)} · {x.slot}
                    </strong>{' '}
                    {label(x.type)}
                    {x.technician_first_name && <> with {x.technician_first_name}</>}
                    <span className={`cl-tag${x.status === 'en_attente_piece' ? ' cl-tag-waiting' : ''}`}>
                      {label(x.status)}
                    </span>
                    {x.part_label && <span className="cl-muted"> · part: {x.part_label}</span>}
                  </li>
                ))}
              </ul>
            )}
          </Block>

          <Block title="Account">
            <p>
              Balance due: <strong className="cl-data">{formatEur(s.account.total_due)}</strong> incl. VAT
            </p>
            {s.account.open_invoices.length > 0 && (
              <ul className="cl-list">
                {s.account.open_invoices.map((f) => (
                  <li key={f.number}>
                    <span className="cl-data">{f.number}</span> · {formatEur(f.incl_vat)} incl. VAT · due{' '}
                    {formatShortDate(f.due_date)}
                    {f.days_late > 0 && <span className="cl-late"> · {f.days_late} days overdue</span>}
                    <span className="cl-muted"> · {f.reminders} reminder(s)</span>
                  </li>
                ))}
              </ul>
            )}
            {s.account.quotes.length > 0 && (
              <>
                <h4>Quotes</h4>
                <ul className="cl-list">
                  {s.account.quotes.map((d) => (
                    <li key={d.quote_id}>
                      {d.subject} · {formatEur(d.amount_excl_vat)} excl. VAT{' '}
                      <span className="cl-tag">{label(d.status)}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Block>

          <Block title={`Contracts${activeContracts.length ? ` (${activeContracts.length} active)` : ''}`}>
            {s.contracts.length === 0 ? (
              <p className="cl-muted">No contract: visits billed at the standard rates.</p>
            ) : (
              <ul className="cl-list">
                {s.contracts.map((k) => (
                  <li key={k.contract_id}>
                    <strong>{k.plan}</strong> · {label(k.status)}
                    {k.end_date && <> · until {formatShortDate(k.end_date)}</>}
                    {k.annual_price_excl_vat !== null && <> · {formatEur(k.annual_price_excl_vat)} excl. VAT/year</>}
                    <span className="cl-muted"> · {label(k.renewal)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Block>

          <Block title={`Equipment (${s.equipment.length})`}>
            <ul className="cl-list">
              {s.equipment.map((e) => (
                <li key={e.equipment_id}>
                  {e.type} {e.brand} {e.model}
                  <span className="cl-muted">
                    {' '}
                    · {e.contract_id ? 'under contract' : 'no contract'}
                    {e.location ? ` · ${e.location}` : ''}
                  </span>
                </li>
              ))}
            </ul>
            {toCheck > 0 && <p className="cl-alert">Leak check due: {toCheck} machine(s).</p>}
          </Block>
        </div>

        {s.open_actions.length > 0 && (
          <Block title="Waiting in the morning queues">
            <ul className="cl-list">
              {s.open_actions.map((a) => (
                <li key={a.id}>
                  <span className="cl-tag">{QUEUE_LABELS[a.queue]}</span> {a.title} · {formatEur(a.amount_eur)}
                </li>
              ))}
            </ul>
          </Block>
        )}

        <Block title="Recent visits">
          {s.recent_visits.length === 0 ? (
            <p className="cl-muted">No visit yet.</p>
          ) : (
            <ul className="cl-list">
              {s.recent_visits.map((x) => (
                <li key={x.reference}>
                  <strong>{formatShortDate(x.date)}</strong> · {label(x.type)} · {label(x.status)}
                  {x.report && <span className="cl-muted"> · {x.report}</span>}
                </li>
              ))}
            </ul>
          )}
        </Block>
    </>
  )
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="cl-block">
      <h3>{title}</h3>
      {children}
    </section>
  )
}
