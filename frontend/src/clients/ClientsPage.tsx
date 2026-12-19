// Customer file: search on the left (phone, name, brand, town, SIRET), the whole account on the right.
// Same layout as the other boxes (Vue): each pane scrolls on its own.
import { useEffect, useRef, useState } from 'react'
import { get } from '../api'
import { formatDateCourte, formatEur } from '../format'
import { FILE_LABELS, label } from '../labels'
import { navigate } from '../router'
import type { ClientResume, ClientSheet } from '../types'
import { LigneBoite, Squelette, Vide, Vue } from '../ui'
import './clients.css'

export default function ClientsPage({ clientId }: { clientId?: string }) {
  const [q, setQ] = useState('')
  const [results, setResults] = useState<ClientResume[] | null>(null)
  const [searching, setSearching] = useState(false)
  const [sheet, setSheet] = useState<ClientSheet | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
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
      get<ClientResume[]>(`/api/clients/search?q=${encodeURIComponent(query)}&limit=20`)
        .then((r) => setResults(r))
        .catch((e: Error) => setErreur(e.message))
        .finally(() => setSearching(false))
    }, 250)
    return () => window.clearTimeout(timer.current)
  }, [q])

  useEffect(() => {
    setSheet(null)
    setErreur(null)
    if (!clientId) return
    get<ClientSheet>(`/api/clients/${encodeURIComponent(clientId)}`)
      .then(setSheet)
      .catch((e: Error) => setErreur(e.message))
  }, [clientId])

  const ouvrir = (id: string) => navigate(`/clients/${encodeURIComponent(id)}`)

  return (
    <Vue
      ouvert={Boolean(clientId)}
      onRetour={() => navigate('/clients')}
      liste={
        <>
          <header className="liste-tete">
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
            <p className="liste-sous">Paris (Sellsy, Sage) and Lyon (EBP) together.</p>
          </header>
          {q.trim().length < 2 ? (
            <Vide titre="Find a customer">
              Type at least two characters: a phone number in any format, a restaurant name, a brand, a town or a
              SIRET.
            </Vide>
          ) : searching && !results ? (
            <Squelette />
          ) : results && results.length === 0 ? (
            <Vide titre="No customer matches">Try a shorter name, or the phone number.</Vide>
          ) : (
            <div className="liste">
              {results?.map((c) => (
                <LigneBoite
                  key={c.id}
                  active={c.id === clientId}
                  onClick={() => ouvrir(c.id)}
                  l={{
                    id: c.id,
                    nom: c.nom,
                    objet: [c.ville, c.site].filter(Boolean).join(' · '),
                    extrait: [c.telephone, c.enseigne && c.enseigne !== c.nom ? c.enseigne : null]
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
          <Vide titre="No customer open">Search on the left, then pick a customer to see the whole file.</Vide>
        ) : erreur ? (
          <Vide titre="This customer file could not be loaded">{erreur}</Vide>
        ) : !sheet ? (
          <Squelette />
        ) : (
          <Fiche s={sheet} />
        )
      }
    />
  )
}

function Fiche({ s }: { s: ClientSheet }) {
  const c = s.client
  return (
    <div className="fil">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1>{c.nom}</h1>
          <p className="fil-sous">
            {c.enseigne && c.enseigne !== c.nom && <span>{c.enseigne}</span>}
            {c.ville && <span>{c.ville}</span>}
            <span className="tag">{c.site}</span>
            {c.telephone && <a href={`tel:${c.telephone.replace(/\s/g, '')}`}>{c.telephone}</a>}
            {c.email && <span>{c.email}</span>}
            {c.siret && <span className="cl-data">SIRET {c.siret}</span>}
          </p>
        </div>
      </header>

      <div className="fil-corps">
        <FicheBlocs s={s} />
      </div>
    </div>
  )
}

/** Le contenu de la fiche (sans en-tête) : repris tel quel sous la carte d'un rappel. */
export function FicheBlocs({ s }: { s: ClientSheet }) {
  const c = s.client
  const actifs = s.contrats.filter((x) => x.statut === 'actif')
  const aControler = s.controles_fluides.filter((x) => x.statut === 'en_retard' || x.statut === 'jamais').length
  return (
    <>
        {c.autres_comptes.length > 0 && (
          <p className="cl-alerte">Same SIRET as {c.autres_comptes.join(', ')} (duplicate account).</p>
        )}

        <div className="cl-grille">
          <Bloc titre="Upcoming visits">
            {s.interventions_a_venir.length === 0 ? (
              <p className="cl-muted">No visit planned.</p>
            ) : (
              <ul className="cl-liste">
                {s.interventions_a_venir.map((x) => (
                  <li key={x.planif_id}>
                    <strong>
                      {formatDateCourte(x.date)} · {x.creneau}
                    </strong>{' '}
                    {label(x.type)}
                    {x.technicien_prenom && <> with {x.technicien_prenom}</>}
                    <span className={`cl-tag${x.statut === 'en_attente_piece' ? ' cl-tag-attente' : ''}`}>
                      {label(x.statut)}
                    </span>
                    {x.piece_libelle && <span className="cl-muted"> · part: {x.piece_libelle}</span>}
                  </li>
                ))}
              </ul>
            )}
          </Bloc>

          <Bloc titre="Account">
            <p>
              Balance due: <strong className="cl-data">{formatEur(s.compte.total_du)}</strong> incl. VAT
            </p>
            {s.compte.factures_ouvertes.length > 0 && (
              <ul className="cl-liste">
                {s.compte.factures_ouvertes.map((f) => (
                  <li key={f.numero}>
                    <span className="cl-data">{f.numero}</span> · {formatEur(f.ttc)} incl. VAT · due{' '}
                    {formatDateCourte(f.echeance)}
                    {f.jours_retard > 0 && <span className="cl-retard"> · {f.jours_retard} days overdue</span>}
                    <span className="cl-muted"> · {f.relances} reminder(s)</span>
                  </li>
                ))}
              </ul>
            )}
            {s.compte.devis.length > 0 && (
              <>
                <h4>Quotes</h4>
                <ul className="cl-liste">
                  {s.compte.devis.map((d) => (
                    <li key={d.devis_id}>
                      {d.objet} · {formatEur(d.montant_ht)} excl. VAT{' '}
                      <span className="cl-tag">{label(d.statut)}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Bloc>

          <Bloc titre={`Contracts${actifs.length ? ` (${actifs.length} active)` : ''}`}>
            {s.contrats.length === 0 ? (
              <p className="cl-muted">No contract: visits billed at the standard rates.</p>
            ) : (
              <ul className="cl-liste">
                {s.contrats.map((k) => (
                  <li key={k.contrat_id}>
                    <strong>{k.formule}</strong> · {label(k.statut)}
                    {k.date_fin && <> · until {formatDateCourte(k.date_fin)}</>}
                    {k.prix_annuel_ht !== null && <> · {formatEur(k.prix_annuel_ht)} excl. VAT/year</>}
                    <span className="cl-muted"> · {label(k.reconduction)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Bloc>

          <Bloc titre={`Equipment (${s.equipements.length})`}>
            <ul className="cl-liste">
              {s.equipements.map((e) => (
                <li key={e.equipement_id}>
                  {e.type} {e.marque} {e.modele}
                  <span className="cl-muted">
                    {' '}
                    · {e.contrat_id ? 'under contract' : 'no contract'}
                    {e.localisation ? ` · ${e.localisation}` : ''}
                  </span>
                </li>
              ))}
            </ul>
            {aControler > 0 && <p className="cl-alerte">Leak check due: {aControler} machine(s).</p>}
          </Bloc>
        </div>

        {s.actions_en_cours.length > 0 && (
          <Bloc titre="Waiting in the morning queues">
            <ul className="cl-liste">
              {s.actions_en_cours.map((a) => (
                <li key={a.id}>
                  <span className="cl-tag">{FILE_LABELS[a.file]}</span> {a.titre} · {formatEur(a.montant_eur)}
                </li>
              ))}
            </ul>
          </Bloc>
        )}

        <Bloc titre="Recent visits">
          {s.interventions_recentes.length === 0 ? (
            <p className="cl-muted">No visit yet.</p>
          ) : (
            <ul className="cl-liste">
              {s.interventions_recentes.map((x) => (
                <li key={x.reference}>
                  <strong>{formatDateCourte(x.date)}</strong> · {label(x.type)} · {label(x.statut)}
                  {x.compte_rendu && <span className="cl-muted"> · {x.compte_rendu}</span>}
                </li>
              ))}
            </ul>
          )}
        </Bloc>
    </>
  )
}

function Bloc({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <section className="cl-bloc">
      <h3>{titre}</h3>
      {children}
    </section>
  )
}
