// Planning: this week's visits (Dec 1–5), by day. For each visit: technician, customer, machine, and where the
// part stands (received, in the van, in the warehouse, missing). Same two-pane layout as the other boxes.
import { useEffect, useMemo, useState } from 'react'
import { get } from '../api'
import { label } from '../labels'
import { Link, navigate } from '../router'
import { LigneBoite, Squelette, Vide, Vue } from '../ui'
import './planning.css'

type Piece = { ref: string; libelle: string; etat: 'received' | 'in_van' | 'in_warehouse' | 'missing'; en_camion: number; au_magasin: number }
type Visite = {
  planif_id: string
  date: string
  creneau: string
  site: string
  client: { id: string; nom: string }
  equipement: { id: string; type: string; marque: string; modele: string } | null
  type: string
  priorite: string
  statut: string
  technicien: { matricule: string; nom: string; absence: string | null }
  piece: Piece | null
  alertes: string[]
  origine: string | null
  note: string | null
}
type Jour = { date: string; nb: number; urgentes: number; alertes: number; techniciens: number }
type Planning = { aujourdhui: string; jours: Jour[]; visites: Visite[]; a_traiter: number }

const PIECE: Record<Piece['etat'], string> = {
  received: 'Part received',
  in_van: "Part already in the technician's van",
  in_warehouse: 'Part in the warehouse: load it into the van',
  missing: 'Part not in stock: order it or reschedule',
}
const PIECE_COURT: Record<Piece['etat'], string> = {
  received: 'Part received',
  in_van: 'Part in the van',
  in_warehouse: 'Part to load',
  missing: 'Part missing',
}

const jourCourt = (iso: string) => {
  const d = new Date(`${iso}T00:00:00`)
  return `${d.toLocaleDateString('en-US', { weekday: 'short' })} ${d.getDate()}`
}
const jourLong = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })

export default function PlanningPage({ planifId }: { planifId?: string }) {
  const [data, setData] = useState<Planning | null>(null)
  const [erreur, setErreur] = useState(false)
  const [jour, setJour] = useState<string | null>(null)
  const [aTraiter, setATraiter] = useState(false)

  useEffect(() => {
    get<Planning>('/api/planning')
      .then((p) => {
        setData(p)
        setJour((j) => j ?? (p.jours.find((x) => x.date === p.aujourdhui)?.date ?? p.jours[0]?.date ?? null))
      })
      .catch(() => setErreur(true))
  }, [])

  const courant = data?.visites.find((v) => v.planif_id === planifId) ?? null
  useEffect(() => {
    if (courant && courant.date !== jour) setJour(courant.date)
  }, [courant]) // eslint-disable-line react-hooks/exhaustive-deps

  const liste = useMemo(
    () => (data?.visites ?? []).filter((v) => v.date === jour && (!aTraiter || v.alertes.length > 0)),
    [data, jour, aTraiter],
  )

  return (
    <Vue
      ouvert={courant !== null}
      onRetour={() => navigate('/planning')}
      liste={
        <>
          <header className="liste-tete">
            <h1>Planning</h1>
            <p className="liste-sous">
              {data ? (
                <>
                  <span>{data.visites.length} visits this week</span>
                  {data.a_traiter > 0 && <span className="tag tag-validation">{data.a_traiter} need attention</span>}
                </>
              ) : (
                'Loading…'
              )}
            </p>
            {data && (
              <div className="segments pl-jours" role="tablist" aria-label="Day">
                {data.jours.map((j) => (
                  <button key={j.date} type="button" role="tab" aria-selected={j.date === jour} onClick={() => setJour(j.date)}>
                    {jourCourt(j.date)} <span className="segments-n">{j.nb}</span>
                  </button>
                ))}
              </div>
            )}
            <label className="pl-filtre">
              <input type="checkbox" checked={aTraiter} onChange={(e) => setATraiter(e.target.checked)} />
              Only visits that need attention
            </label>
          </header>
          {erreur && !data ? (
            <Vide titre="The planning could not be loaded">Try again in a moment.</Vide>
          ) : !data ? (
            <Squelette />
          ) : liste.length === 0 ? (
            <Vide titre={aTraiter ? 'Nothing to fix that day' : 'No visit that day'} />
          ) : (
            <div className="liste">
              {liste.map((v) => (
                <LigneBoite
                  key={v.planif_id}
                  active={v.planif_id === planifId}
                  onClick={() => navigate(`/planning/${v.planif_id}`)}
                  l={{
                    id: v.planif_id,
                    nom: v.client.nom,
                    quand: v.creneau,
                    objet: `${label(v.type)} · ${v.technicien.nom}`,
                    extrait: v.piece ? `${PIECE_COURT[v.piece.etat]}: ${v.piece.libelle}` : null,
                    fort: v.alertes.length > 0,
                    etiquettes: (
                      <>
                        {v.priorite === 'P1' && <span className="tag tag-erreur">Urgent</span>}
                        <span className="tag">{v.site}</span>
                        {v.alertes.length > 0 && <span className="tag tag-validation">To fix</span>}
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
        !courant ? (
          <Vide titre="No visit open">Pick a visit on the left to see the technician, the machine and the part.</Vide>
        ) : (
          <Detail v={courant} />
        )
      }
    />
  )
}

function Detail({ v }: { v: Visite }) {
  return (
    <div className="fil">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1>{v.client.nom}</h1>
          <p className="fil-sous">
            <span>
              {jourLong(v.date)} · {v.creneau}
            </span>
            <span className="tag">{v.site}</span>
            <span className={`tag${v.priorite === 'P1' ? ' tag-erreur' : ''}`}>{label(v.priorite)}</span>
            <span className="tag">{label(v.statut)}</span>
          </p>
        </div>
        <div className="fil-actions">
          <Link to={`/clients/${v.client.id}`} className="btn">
            Customer file
          </Link>
        </div>
      </header>
      <div className="fil-corps">
        {v.alertes.map((a) => (
          <p key={a} className="pl-alerte">
            {a}
          </p>
        ))}
        <div className="pl-grille">
          <section className="pl-bloc">
            <h3>Visit</h3>
            <dl>
              <dt>Type</dt>
              <dd>{label(v.type)}</dd>
              <dt>Technician</dt>
              <dd>
                {v.technicien.nom}
                {v.technicien.absence && <span className="pl-rouge"> · {v.technicien.absence}</span>}
              </dd>
              {v.origine && (
                <>
                  <dt>Follows visit</dt>
                  <dd className="pl-data">{v.origine}</dd>
                </>
              )}
              <dt>Reference</dt>
              <dd className="pl-data">{v.planif_id}</dd>
            </dl>
          </section>
          <section className="pl-bloc">
            <h3>Machine</h3>
            {v.equipement ? (
              <dl>
                <dt>Type</dt>
                <dd>{v.equipement.type}</dd>
                <dt>Model</dt>
                <dd>
                  {v.equipement.marque} {v.equipement.modele}
                </dd>
                <dt>Reference</dt>
                <dd className="pl-data">{v.equipement.id}</dd>
              </dl>
            ) : (
              <p className="pl-muted">Machine not identified in the fleet.</p>
            )}
          </section>
          <section className="pl-bloc">
            <h3>Part</h3>
            {v.piece ? (
              <>
                <p className={`pl-etat pl-etat-${v.piece.etat}`}>{PIECE[v.piece.etat]}</p>
                <dl>
                  <dt>Part</dt>
                  <dd>
                    {v.piece.libelle} <span className="pl-data">({v.piece.ref})</span>
                  </dd>
                  <dt>In the van</dt>
                  <dd>{v.piece.en_camion}</dd>
                  <dt>{v.site} warehouse</dt>
                  <dd>{v.piece.au_magasin}</dd>
                </dl>
              </>
            ) : (
              <p className="pl-muted">No specific part expected.</p>
            )}
          </section>
          {v.note && (
            <section className="pl-bloc">
              <h3>Dispatch note</h3>
              <p className="pl-note">{v.note}</p>
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
