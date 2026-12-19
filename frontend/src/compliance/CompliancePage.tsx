// Checks & warranties: refrigerant leak checks due (F-gas rules) and manufacturer warranty claims.
// Same two-pane layout as the other boxes.
import { useEffect, useMemo, useState } from 'react'
import { get } from '../api'
import { formatDateCourte, formatEur } from '../format'
import { Link } from '../router'
import { LigneBoite, Squelette, Vide, Vue } from '../ui'
import '../planning/planning.css'

type Client = { id: string; nom: string; site: string } | null
type Controle = {
  equipement_id: string
  type: string
  marque: string | null
  modele: string | null
  fluide: string
  charge_kg: number | null
  teq_co2: number | null
  periodicite_mois: number | null
  dernier_controle: string | null
  echeance: string | null
  jours_retard: number | null
  statut: 'jamais' | 'en_retard'
  sous_contrat: boolean
  prix_controle_ht: number
  client: NonNullable<Client>
}
type Garantie = {
  demande_id: string
  statut: 'pending' | 'accepted' | 'refused' | 'refused_late'
  fabricant: string
  ref_piece: string
  piece: string
  date_demande: string | null
  age_jours: number | null
  montant_reclame_ht: number
  avoir_ht: number
  intervention_id: string
  equipement: string | null
  client: Client
}
type Controles = { resume: { nb: number; jamais: number; en_retard: number; sous_contrat: number; facturable_eur: number }; items: Controle[] }
type Garanties = {
  resume: { nb: number; en_attente: number; en_attente_eur: number; age_median_jours: number | null; refus_hors_delai: number; perdu_hors_delai_eur: number; avoirs_eur: number }
  items: Garantie[]
}

const GAR: Record<Garantie['statut'], [string, string]> = {
  pending: ['Pending', 'tag-validation'],
  accepted: ['Accepted', 'tag-traite'],
  refused: ['Refused', 'tag-erreur'],
  refused_late: ['Refused: filed too late', 'tag-erreur'],
}
const n = (x: number) => x.toLocaleString('en-US')

export default function CompliancePage() {
  const [onglet, setOnglet] = useState<'controles' | 'garanties'>('controles')
  const [ctrl, setCtrl] = useState<Controles | null>(null)
  const [gar, setGar] = useState<Garanties | null>(null)
  const [erreur, setErreur] = useState(false)
  const [sel, setSel] = useState<string | null>(null)

  useEffect(() => {
    get<Controles>('/api/controles').then(setCtrl, () => setErreur(true))
    get<Garanties>('/api/garanties').then(setGar, () => setErreur(true))
  }, [])

  const changer = (o: 'controles' | 'garanties') => {
    setOnglet(o)
    setSel(null)
  }
  const cSel = useMemo(() => ctrl?.items.find((x) => x.equipement_id === sel) ?? null, [ctrl, sel])
  const gSel = useMemo(() => gar?.items.find((x) => x.demande_id === sel) ?? null, [gar, sel])

  return (
    <Vue
      ouvert={sel !== null}
      onRetour={() => setSel(null)}
      liste={
        <>
          <header className="liste-tete">
            <h1>Checks &amp; warranties</h1>
            <div className="segments" role="tablist" aria-label="List">
              <button type="button" role="tab" aria-selected={onglet === 'controles'} onClick={() => changer('controles')}>
                Leak checks <span className="segments-n">{ctrl ? n(ctrl.resume.nb) : ''}</span>
              </button>
              <button type="button" role="tab" aria-selected={onglet === 'garanties'} onClick={() => changer('garanties')}>
                Warranty claims <span className="segments-n">{gar ? n(gar.resume.nb) : ''}</span>
              </button>
            </div>
            {onglet === 'controles' && ctrl && (
              <p className="liste-sous">
                {n(ctrl.resume.jamais)} never checked · {n(ctrl.resume.en_retard)} overdue ·{' '}
                {formatEur(ctrl.resume.facturable_eur, true)} billable outside contracts
              </p>
            )}
            {onglet === 'garanties' && gar && (
              <p className="liste-sous">
                {gar.resume.en_attente} pending ({formatEur(gar.resume.en_attente_eur, true)}, median{' '}
                {gar.resume.age_median_jours} days) · {gar.resume.refus_hors_delai} refused for filing late (
                {formatEur(gar.resume.perdu_hors_delai_eur, true)} lost)
              </p>
            )}
          </header>
          {erreur && !ctrl && !gar ? (
            <Vide titre="This list could not be loaded">Try again in a moment.</Vide>
          ) : onglet === 'controles' ? (
            !ctrl ? (
              <Squelette />
            ) : (
              <div className="liste">
                {ctrl.items.map((x) => (
                  <LigneBoite
                    key={x.equipement_id}
                    active={x.equipement_id === sel}
                    onClick={() => setSel(x.equipement_id)}
                    l={{
                      id: x.equipement_id,
                      nom: x.client.nom,
                      quand: x.statut === 'jamais' ? 'never checked' : `${n(x.jours_retard ?? 0)} d late`,
                      objet: `${x.type} · ${x.fluide}, ${x.teq_co2} t CO₂e`,
                      fort: x.statut === 'jamais',
                      etiquettes: (
                        <>
                          <span className="tag">{x.client.site}</span>
                          <span className={`tag${x.sous_contrat ? ' tag-traite' : ''}`}>
                            {x.sous_contrat ? 'Under contract' : `${formatEur(x.prix_controle_ht)} to bill`}
                          </span>
                        </>
                      ),
                    }}
                  />
                ))}
                {ctrl.items.length < ctrl.resume.nb && (
                  <p className="pl-muted pl-pied">
                    Showing the {n(ctrl.items.length)} most urgent of {n(ctrl.resume.nb)}.
                  </p>
                )}
              </div>
            )
          ) : !gar ? (
            <Squelette />
          ) : (
            <div className="liste">
              {gar.items.map((x) => (
                <LigneBoite
                  key={x.demande_id}
                  active={x.demande_id === sel}
                  onClick={() => setSel(x.demande_id)}
                  l={{
                    id: x.demande_id,
                    nom: `${x.fabricant} · ${x.piece}`,
                    quand: x.age_jours !== null ? `${n(x.age_jours)} d` : undefined,
                    objet: x.client ? x.client.nom : x.intervention_id,
                    fort: x.statut === 'pending',
                    etiquettes: (
                      <>
                        <span className={`tag ${GAR[x.statut][1]}`}>{GAR[x.statut][0]}</span>
                        <span className="tag">{formatEur(x.montant_reclame_ht)}</span>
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
        onglet === 'controles' && cSel ? (
          <DetailControle x={cSel} />
        ) : onglet === 'garanties' && gSel ? (
          <DetailGarantie x={gSel} />
        ) : (
          <Vide titre="Nothing open">Pick a line on the left.</Vide>
        )
      }
    />
  )
}

function DetailControle({ x }: { x: Controle }) {
  return (
    <div className="fil">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1>{x.client.nom}</h1>
          <p className="fil-sous">
            <span>
              {x.type} {x.marque} {x.modele}
            </span>
            <span className="tag">{x.client.site}</span>
            <span className="tag tag-erreur">{x.statut === 'jamais' ? 'Never checked' : 'Check overdue'}</span>
          </p>
        </div>
        <div className="fil-actions">
          <Link to={`/clients/${x.client.id}`} className="btn">
            Customer file
          </Link>
        </div>
      </header>
      <div className="fil-corps">
        <p className="pl-alerte">
          {x.statut === 'jamais'
            ? 'No leak check on record for a machine that requires one: schedule it.'
            : `Last check on ${formatDateCourte(x.dernier_controle!)}, due on ${formatDateCourte(x.echeance!)}: schedule it.`}
        </p>
        <div className="pl-grille">
          <section className="pl-bloc">
            <h3>Refrigerant</h3>
            <dl>
              <dt>Fluid</dt>
              <dd>{x.fluide}</dd>
              <dt>Charge</dt>
              <dd>{x.charge_kg !== null ? `${x.charge_kg} kg` : 'unknown'}</dd>
              <dt>CO₂ equivalent</dt>
              <dd>{x.teq_co2} t</dd>
              <dt>Check every</dt>
              <dd>{x.periodicite_mois} months</dd>
            </dl>
          </section>
          <section className="pl-bloc">
            <h3>Billing</h3>
            <dl>
              <dt>Contract</dt>
              <dd>{x.sous_contrat ? 'Covered by the contract' : 'No contract'}</dd>
              <dt>Price</dt>
              <dd>{x.sous_contrat ? 'Included' : `${formatEur(x.prix_controle_ht)} excl. VAT`}</dd>
              <dt>Machine</dt>
              <dd className="pl-data">{x.equipement_id}</dd>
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

function DetailGarantie({ x }: { x: Garantie }) {
  const [libelle, teinte] = GAR[x.statut]
  return (
    <div className="fil">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1>
            {x.fabricant} · {x.piece}
          </h1>
          <p className="fil-sous">
            <span className={`tag ${teinte}`}>{libelle}</span>
            {x.client && <span>{x.client.nom}</span>}
            {x.client && <span className="tag">{x.client.site}</span>}
          </p>
        </div>
        {x.client && (
          <div className="fil-actions">
            <Link to={`/clients/${x.client.id}`} className="btn">
              Customer file
            </Link>
          </div>
        )}
      </header>
      <div className="fil-corps">
        {x.statut === 'pending' && (
          <p className="pl-alerte">
            Waiting for {x.fabricant} for {x.age_jours} days: chase the manufacturer.
          </p>
        )}
        <div className="pl-grille">
          <section className="pl-bloc">
            <h3>Claim</h3>
            <dl>
              <dt>Reference</dt>
              <dd className="pl-data">{x.demande_id}</dd>
              <dt>Filed on</dt>
              <dd>{x.date_demande ? formatDateCourte(x.date_demande) : 'unknown'}</dd>
              <dt>Claimed</dt>
              <dd>{formatEur(x.montant_reclame_ht)} excl. VAT</dd>
              <dt>Credit note</dt>
              <dd>{x.avoir_ht ? `${formatEur(x.avoir_ht)} excl. VAT` : 'none yet'}</dd>
            </dl>
          </section>
          <section className="pl-bloc">
            <h3>Part and visit</h3>
            <dl>
              <dt>Part</dt>
              <dd>
                {x.piece} <span className="pl-data">({x.ref_piece})</span>
              </dd>
              <dt>Machine</dt>
              <dd>{x.equipement ?? 'not identified'}</dd>
              <dt>Visit</dt>
              <dd className="pl-data">{x.intervention_id}</dd>
            </dl>
          </section>
        </div>
      </div>
    </div>
  )
}
