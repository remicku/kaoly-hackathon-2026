// Checks & warranties: refrigerant leak checks due (F-gas rules) and manufacturer warranty claims.
// Same two-pane layout as the other inboxes.
import { useEffect, useMemo, useState } from 'react'
import { get } from '../api'
import { formatShortDate, formatEur } from '../format'
import { Link } from '../router'
import { InboxRow, Skeleton, Empty, View } from '../ui'
import '../planning/planning.css'

type ClientInfo = { id: string; name: string; site: string } | null
type LeakCheck = {
  equipment_id: string
  type: string
  brand: string | null
  model: string | null
  refrigerant: string
  charge_kg: number | null
  teq_co2: number | null
  interval_months: number | null
  last_check: string | null
  due_date: string | null
  days_late: number | null
  status: 'never' | 'overdue'
  under_contract: boolean
  check_price_excl_vat: number
  client: NonNullable<ClientInfo>
}
type Warranty = {
  claim_id: string
  status: 'pending' | 'accepted' | 'refused' | 'refused_late'
  manufacturer: string
  part_ref: string
  part: string
  requested_on: string | null
  age_days: number | null
  claimed_excl_vat: number
  credit_excl_vat: number
  intervention_id: string
  equipment: string | null
  client: ClientInfo
}
type LeakChecks = { summary: { count: number; never: number; overdue: number; under_contract: number; billable_eur: number }; items: LeakCheck[] }
type Warranties = {
  summary: { count: number; pending: number; pending_eur: number; median_age_days: number | null; refused_late: number; lost_late_eur: number; credits_eur: number }
  items: Warranty[]
}

const WARRANTY: Record<Warranty['status'], [string, string]> = {
  pending: ['Pending', 'tag-approval'],
  accepted: ['Accepted', 'tag-done'],
  refused: ['Refused', 'tag-error'],
  refused_late: ['Refused: filed too late', 'tag-error'],
}
const n = (x: number) => x.toLocaleString('en-US')

export default function CompliancePage() {
  const [tab, setTab] = useState<'leak_checks' | 'warranties'>('leak_checks')
  const [ctrl, setCtrl] = useState<LeakChecks | null>(null)
  const [warranty, setWarranty] = useState<Warranties | null>(null)
  const [error, setError] = useState(false)
  const [sel, setSel] = useState<string | null>(null)

  useEffect(() => {
    get<LeakChecks>('/api/leak-checks').then(setCtrl, () => setError(true))
    get<Warranties>('/api/warranties').then(setWarranty, () => setError(true))
  }, [])

  const switchTab = (o: 'leak_checks' | 'warranties') => {
    setTab(o)
    setSel(null)
  }
  const checkSel = useMemo(() => ctrl?.items.find((x) => x.equipment_id === sel) ?? null, [ctrl, sel])
  const warrantySel = useMemo(() => warranty?.items.find((x) => x.claim_id === sel) ?? null, [warranty, sel])

  return (
    <View
      open={sel !== null}
      onBack={() => setSel(null)}
      list={
        <>
          <header className="list-head">
            <h1>Checks &amp; warranties</h1>
            <div className="segments" role="tablist" aria-label="List">
              <button type="button" role="tab" aria-selected={tab === 'leak_checks'} onClick={() => switchTab('leak_checks')}>
                Leak checks <span className="segments-n">{ctrl ? n(ctrl.summary.count) : ''}</span>
              </button>
              <button type="button" role="tab" aria-selected={tab === 'warranties'} onClick={() => switchTab('warranties')}>
                Warranty claims <span className="segments-n">{warranty ? n(warranty.summary.count) : ''}</span>
              </button>
            </div>
            {tab === 'leak_checks' && ctrl && (
              <p className="list-sub">
                {n(ctrl.summary.never)} never checked · {n(ctrl.summary.overdue)} overdue ·{' '}
                {formatEur(ctrl.summary.billable_eur, true)} billable outside contracts
              </p>
            )}
            {tab === 'warranties' && warranty && (
              <p className="list-sub">
                {warranty.summary.pending} pending ({formatEur(warranty.summary.pending_eur, true)}, median{' '}
                {warranty.summary.median_age_days} days) · {warranty.summary.refused_late} refused for filing late (
                {formatEur(warranty.summary.lost_late_eur, true)} lost)
              </p>
            )}
          </header>
          {error && !ctrl && !warranty ? (
            <Empty title="This list could not be loaded">Try again in a moment.</Empty>
          ) : tab === 'leak_checks' ? (
            !ctrl ? (
              <Skeleton />
            ) : (
              <div className="list">
                {ctrl.items.map((x) => (
                  <InboxRow
                    key={x.equipment_id}
                    active={x.equipment_id === sel}
                    onClick={() => setSel(x.equipment_id)}
                    l={{
                      id: x.equipment_id,
                      name: x.client.name,
                      relativeTime: x.status === 'never' ? 'never checked' : `${n(x.days_late ?? 0)} d late`,
                      subject: `${x.type} · ${x.refrigerant}, ${x.teq_co2} t CO₂e`,
                      bold: x.status === 'never',
                      labels: (
                        <>
                          <span className="tag">{x.client.site}</span>
                          <span className={`tag${x.under_contract ? ' tag-done' : ''}`}>
                            {x.under_contract ? 'Under contract' : `${formatEur(x.check_price_excl_vat)} to bill`}
                          </span>
                        </>
                      ),
                    }}
                  />
                ))}
                {ctrl.items.length < ctrl.summary.count && (
                  <p className="pl-muted pl-foot">
                    Showing the {n(ctrl.items.length)} most urgent of {n(ctrl.summary.count)}.
                  </p>
                )}
              </div>
            )
          ) : !warranty ? (
            <Skeleton />
          ) : (
            <div className="list">
              {warranty.items.map((x) => (
                <InboxRow
                  key={x.claim_id}
                  active={x.claim_id === sel}
                  onClick={() => setSel(x.claim_id)}
                  l={{
                    id: x.claim_id,
                    name: `${x.manufacturer} · ${x.part}`,
                    relativeTime: x.age_days !== null ? `${n(x.age_days)} d` : undefined,
                    subject: x.client ? x.client.name : x.intervention_id,
                    bold: x.status === 'pending',
                    labels: (
                      <>
                        <span className={`tag ${WARRANTY[x.status][1]}`}>{WARRANTY[x.status][0]}</span>
                        <span className="tag">{formatEur(x.claimed_excl_vat)}</span>
                      </>
                    ),
                  }}
                />
              ))}
            </div>
          )}
        </>
      }
      detail={
        tab === 'leak_checks' && checkSel ? (
          <LeakCheckDetail x={checkSel} />
        ) : tab === 'warranties' && warrantySel ? (
          <WarrantyDetail x={warrantySel} />
        ) : (
          <Empty title="Nothing open">Pick a line on the left.</Empty>
        )
      }
    />
  )
}

function LeakCheckDetail({ x }: { x: LeakCheck }) {
  return (
    <div className="thread">
      <header className="thread-head">
        <div className="thread-titles">
          <h1>{x.client.name}</h1>
          <p className="thread-sub">
            <span>
              {x.type} {x.brand} {x.model}
            </span>
            <span className="tag">{x.client.site}</span>
            <span className="tag tag-error">{x.status === 'never' ? 'Never checked' : 'Check overdue'}</span>
          </p>
        </div>
        <div className="thread-actions">
          <Link to={`/clients/${x.client.id}`} className="btn">
            Customer file
          </Link>
        </div>
      </header>
      <div className="thread-body">
        <p className="pl-alert">
          {x.status === 'never'
            ? 'No leak check on record for a machine that requires one: schedule it.'
            : `Last check on ${formatShortDate(x.last_check!)}, due on ${formatShortDate(x.due_date!)}: schedule it.`}
        </p>
        <div className="pl-grid">
          <section className="pl-block">
            <h3>Refrigerant</h3>
            <dl>
              <dt>Fluid</dt>
              <dd>{x.refrigerant}</dd>
              <dt>Charge</dt>
              <dd>{x.charge_kg !== null ? `${x.charge_kg} kg` : 'unknown'}</dd>
              <dt>CO₂ equivalent</dt>
              <dd>{x.teq_co2} t</dd>
              <dt>Check every</dt>
              <dd>{x.interval_months} months</dd>
            </dl>
          </section>
          <section className="pl-block">
            <h3>Billing</h3>
            <dl>
              <dt>Contract</dt>
              <dd>{x.under_contract ? 'Covered by the contract' : 'No contract'}</dd>
              <dt>Price</dt>
              <dd>{x.under_contract ? 'Included' : `${formatEur(x.check_price_excl_vat)} excl. VAT`}</dd>
              <dt>Machine</dt>
              <dd className="pl-data">{x.equipment_id}</dd>
            </dl>
          </section>
        </div>
        <p className="pl-muted">
          Rule: a check every 12 months above 5 t CO₂e, every 6 months above 50 t (EU F-gas regulation), from the
          fleet file and the visit history.
        </p>
      </div>
    </div>
  )
}

function WarrantyDetail({ x }: { x: Warranty }) {
  const [label, tint] = WARRANTY[x.status]
  return (
    <div className="thread">
      <header className="thread-head">
        <div className="thread-titles">
          <h1>
            {x.manufacturer} · {x.part}
          </h1>
          <p className="thread-sub">
            <span className={`tag ${tint}`}>{label}</span>
            {x.client && <span>{x.client.name}</span>}
            {x.client && <span className="tag">{x.client.site}</span>}
          </p>
        </div>
        {x.client && (
          <div className="thread-actions">
            <Link to={`/clients/${x.client.id}`} className="btn">
              Customer file
            </Link>
          </div>
        )}
      </header>
      <div className="thread-body">
        {x.status === 'pending' && (
          <p className="pl-alert">
            Waiting for {x.manufacturer} for {x.age_days} days: chase the manufacturer.
          </p>
        )}
        <div className="pl-grid">
          <section className="pl-block">
            <h3>Claim</h3>
            <dl>
              <dt>Reference</dt>
              <dd className="pl-data">{x.claim_id}</dd>
              <dt>Filed on</dt>
              <dd>{x.requested_on ? formatShortDate(x.requested_on) : 'unknown'}</dd>
              <dt>Claimed</dt>
              <dd>{formatEur(x.claimed_excl_vat)} excl. VAT</dd>
              <dt>Credit note</dt>
              <dd>{x.credit_excl_vat ? `${formatEur(x.credit_excl_vat)} excl. VAT` : 'none yet'}</dd>
            </dl>
          </section>
          <section className="pl-block">
            <h3>Part and visit</h3>
            <dl>
              <dt>Part</dt>
              <dd>
                {x.part} <span className="pl-data">({x.part_ref})</span>
              </dd>
              <dt>Machine</dt>
              <dd>{x.equipment ?? 'not identified'}</dd>
              <dt>Visit</dt>
              <dd className="pl-data">{x.intervention_id}</dd>
            </dl>
          </section>
        </div>
      </div>
    </div>
  )
}
