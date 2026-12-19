// Planning: this week's visits (Dec 1–5), by day. For each visit: technician, customer, machine, and where the
// part stands (received, in the van, in the warehouse, missing). Same two-pane layout as the other inboxes.
import { useEffect, useMemo, useState } from 'react'
import { get } from '../api'
import { label } from '../labels'
import { Link, navigate } from '../router'
import { InboxRow, Skeleton, Empty, View } from '../ui'
import './planning.css'

type Part = { ref: string; label: string; state: 'received' | 'in_van' | 'in_warehouse' | 'missing'; in_van: number; in_warehouse: number }
type Visit = {
  visit_id: string
  date: string
  slot: string
  site: string
  client: { id: string; name: string }
  equipment: { id: string; type: string; brand: string; model: string } | null
  type: string
  priority: string
  status: string
  technician: { staff_id: string; name: string; absence: string | null }
  part: Part | null
  alerts: string[]
  origin: string | null
  note: string | null
}
type Day = { date: string; count: number; urgent: number; alerts: number; technicians: number }
type Planning = { today: string; days: Day[]; visits: Visit[]; to_handle: number }

const PART: Record<Part['state'], string> = {
  received: 'Part received',
  in_van: "Part already in the technician's van",
  in_warehouse: 'Part in the warehouse: load it into the van',
  missing: 'Part not in stock: order it or reschedule',
}
const PART_SHORT: Record<Part['state'], string> = {
  received: 'Part received',
  in_van: 'Part in the van',
  in_warehouse: 'Part to load',
  missing: 'Part missing',
}

const shortDay = (iso: string) => {
  const d = new Date(`${iso}T00:00:00`)
  return `${d.toLocaleDateString('en-US', { weekday: 'short' })} ${d.getDate()}`
}
const longDay = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })

export default function PlanningPage({ visitId }: { visitId?: string }) {
  const [data, setData] = useState<Planning | null>(null)
  const [error, setError] = useState(false)
  const [day, setDay] = useState<string | null>(null)
  const [toHandle, setToHandle] = useState(false)

  useEffect(() => {
    get<Planning>('/api/planning')
      .then((p) => {
        setData(p)
        setDay((j) => j ?? (p.days.find((x) => x.date === p.today)?.date ?? p.days[0]?.date ?? null))
      })
      .catch(() => setError(true))
  }, [])

  const current = data?.visits.find((v) => v.visit_id === visitId) ?? null
  useEffect(() => {
    if (current && current.date !== day) setDay(current.date)
  }, [current]) // eslint-disable-line react-hooks/exhaustive-deps

  const list = useMemo(
    () => (data?.visits ?? []).filter((v) => v.date === day && (!toHandle || v.alerts.length > 0)),
    [data, day, toHandle],
  )

  return (
    <View
      open={current !== null}
      onBack={() => navigate('/planning')}
      list={
        <>
          <header className="list-head">
            <h1>Planning</h1>
            <p className="list-sub">
              {data ? (
                <>
                  <span>{data.visits.length} visits this week</span>
                  {data.to_handle > 0 && <span className="tag tag-approval">{data.to_handle} need attention</span>}
                </>
              ) : (
                'Loading…'
              )}
            </p>
            {data && (
              <div className="segments pl-days" role="tablist" aria-label="Day">
                {data.days.map((j) => (
                  <button key={j.date} type="button" role="tab" aria-selected={j.date === day} onClick={() => setDay(j.date)}>
                    {shortDay(j.date)} <span className="segments-n">{j.count}</span>
                  </button>
                ))}
              </div>
            )}
            <label className="pl-filter">
              <input type="checkbox" checked={toHandle} onChange={(e) => setToHandle(e.target.checked)} />
              Only visits that need attention
            </label>
          </header>
          {error && !data ? (
            <Empty title="The planning could not be loaded">Try again in a moment.</Empty>
          ) : !data ? (
            <Skeleton />
          ) : list.length === 0 ? (
            <Empty title={toHandle ? 'Nothing to fix that day' : 'No visit that day'} />
          ) : (
            <div className="list">
              {list.map((v) => (
                <InboxRow
                  key={v.visit_id}
                  active={v.visit_id === visitId}
                  onClick={() => navigate(`/planning/${v.visit_id}`)}
                  l={{
                    id: v.visit_id,
                    name: v.client.name,
                    relativeTime: v.slot,
                    subject: `${label(v.type)} · ${v.technician.name}`,
                    excerpt: v.part ? `${PART_SHORT[v.part.state]}: ${v.part.label}` : null,
                    bold: v.alerts.length > 0,
                    labels: (
                      <>
                        {v.priority === 'P1' && <span className="tag tag-error">Urgent</span>}
                        <span className="tag">{v.site}</span>
                        {v.alerts.length > 0 && <span className="tag tag-approval">To fix</span>}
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
        !current ? (
          <Empty title="No visit open">Pick a visit on the left to see the technician, the machine and the part.</Empty>
        ) : (
          <Detail v={current} />
        )
      }
    />
  )
}

function Detail({ v }: { v: Visit }) {
  return (
    <div className="thread">
      <header className="thread-head">
        <div className="thread-titles">
          <h1>{v.client.name}</h1>
          <p className="thread-sub">
            <span>
              {longDay(v.date)} · {v.slot}
            </span>
            <span className="tag">{v.site}</span>
            <span className={`tag${v.priority === 'P1' ? ' tag-error' : ''}`}>{label(v.priority)}</span>
            <span className="tag">{label(v.status)}</span>
          </p>
        </div>
        <div className="thread-actions">
          <Link to={`/clients/${v.client.id}`} className="btn">
            Customer file
          </Link>
        </div>
      </header>
      <div className="thread-body">
        {v.alerts.map((a) => (
          <p key={a} className="pl-alert">
            {a}
          </p>
        ))}
        <div className="pl-grid">
          <section className="pl-block">
            <h3>Visit</h3>
            <dl>
              <dt>Type</dt>
              <dd>{label(v.type)}</dd>
              <dt>Technician</dt>
              <dd>
                {v.technician.name}
                {v.technician.absence && <span className="pl-red"> · {v.technician.absence}</span>}
              </dd>
              {v.origin && (
                <>
                  <dt>Follows visit</dt>
                  <dd className="pl-data">{v.origin}</dd>
                </>
              )}
              <dt>Reference</dt>
              <dd className="pl-data">{v.visit_id}</dd>
            </dl>
          </section>
          <section className="pl-block">
            <h3>Machine</h3>
            {v.equipment ? (
              <dl>
                <dt>Type</dt>
                <dd>{v.equipment.type}</dd>
                <dt>Model</dt>
                <dd>
                  {v.equipment.brand} {v.equipment.model}
                </dd>
                <dt>Reference</dt>
                <dd className="pl-data">{v.equipment.id}</dd>
              </dl>
            ) : (
              <p className="pl-muted">Machine not identified in the fleet.</p>
            )}
          </section>
          <section className="pl-block">
            <h3>Part</h3>
            {v.part ? (
              <>
                <p className={`pl-state pl-state-${v.part.state}`}>{PART[v.part.state]}</p>
                <dl>
                  <dt>Part</dt>
                  <dd>
                    {v.part.label} <span className="pl-data">({v.part.ref})</span>
                  </dd>
                  <dt>In the van</dt>
                  <dd>{v.part.in_van}</dd>
                  <dt>{v.site} warehouse</dt>
                  <dd>{v.part.in_warehouse}</dd>
                </dl>
              </>
            ) : (
              <p className="pl-muted">No specific part expected.</p>
            )}
          </section>
          {v.note && (
            <section className="pl-block">
              <h3>Dispatch note</h3>
              <p className="pl-note">{v.note}</p>
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
