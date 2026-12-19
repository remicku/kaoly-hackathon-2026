// Fiche client : recherche (téléphone, nom, enseigne, ville, SIRET) puis tout le dossier sur une page.
// Autonome : à brancher comme onglet du bureau (<ClientsPage />), ou avec clientId pour ouvrir une fiche.
import { useEffect, useRef, useState } from 'react'
import { get } from '../api'
import { formatDateCourte, formatEur } from '../format'
import { FILE_LABELS, label } from '../labels'
import type { ClientResume, ClientSheet } from '../types'
import './clients.css'

export default function ClientsPage({ clientId }: { clientId?: string }) {
  const [q, setQ] = useState('')
  const [results, setResults] = useState<ClientResume[] | null>(null)
  const [selected, setSelected] = useState<string | null>(clientId ?? null)
  const [sheet, setSheet] = useState<ClientSheet | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => {
    window.clearTimeout(timer.current)
    if (q.trim().length < 2) {
      setResults(null)
      return
    }
    timer.current = window.setTimeout(() => {
      get<ClientResume[]>(`/api/clients/search?q=${encodeURIComponent(q.trim())}`)
        .then(setResults)
        .catch((e: Error) => setErreur(e.message))
    }, 250)
    return () => window.clearTimeout(timer.current)
  }, [q])

  useEffect(() => {
    if (!selected) return
    setSheet(null)
    setErreur(null)
    get<ClientSheet>(`/api/clients/${encodeURIComponent(selected)}`)
      .then(setSheet)
      .catch((e: Error) => setErreur(e.message))
  }, [selected])

  return (
    <div className="cl-page">
      <h1 className="cl-h1">Fiche client</h1>
      <div className="cl-search">
        <label htmlFor="cl-q">Rechercher un client</label>
        <input
          id="cl-q"
          className="cl-input"
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Téléphone, nom, enseigne, ville ou SIRET (Paris et Lyon)"
          autoComplete="off"
        />
        {results && (
          <ul className="cl-results" aria-label="Résultats">
            {results.length === 0 && <li className="cl-muted cl-pad">Aucun client ne correspond.</li>}
            {results.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  className={`cl-result${c.id === selected ? ' cl-result-active' : ''}`}
                  onClick={() => setSelected(c.id)}
                >
                  <strong>{c.nom}</strong>
                  <span className="cl-muted">
                    {[c.ville, c.site, c.telephone].filter(Boolean).join(' · ')}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {erreur && (
        <p className="cl-erreur" role="alert">
          {erreur}
        </p>
      )}
      {selected && !sheet && !erreur && <p className="cl-muted">Chargement de la fiche…</p>}
      {sheet && <Fiche s={sheet} />}
    </div>
  )
}

function Fiche({ s }: { s: ClientSheet }) {
  const c = s.client
  const actifs = s.contrats.filter((x) => x.statut === 'actif')
  return (
    <article className="cl-fiche" aria-labelledby="cl-nom">
      <header className="cl-tete">
        <h2 id="cl-nom">{c.nom}</h2>
        <p className="cl-muted">
          {[c.enseigne && c.enseigne !== c.nom ? c.enseigne : null, c.ville, `site de ${c.site}`]
            .filter(Boolean)
            .join(' · ')}
        </p>
        <p className="cl-contact">
          {c.telephone && <a href={`tel:${c.telephone.replace(/\s/g, '')}`}>{c.telephone}</a>}
          {c.email && <span>{c.email}</span>}
          {c.siret && <span className="cl-data">SIRET {c.siret}</span>}
        </p>
        {c.autres_comptes.length > 0 && (
          <p className="cl-alerte">Même SIRET que : {c.autres_comptes.join(', ')} (doublon de compte).</p>
        )}
      </header>

      <div className="cl-grille">
        <Bloc titre="Prochaines interventions">
          {s.interventions_a_venir.length === 0 ? (
            <p className="cl-muted">Aucune intervention prévue.</p>
          ) : (
            <ul className="cl-liste">
              {s.interventions_a_venir.map((x) => (
                <li key={x.planif_id}>
                  <strong>
                    {formatDateCourte(x.date)} · {x.creneau}
                  </strong>{' '}
                  {label(x.type)}
                  {x.technicien_prenom && <> avec {x.technicien_prenom}</>}
                  <span className={`cl-tag${x.statut === 'en_attente_piece' ? ' cl-tag-attente' : ''}`}>
                    {label(x.statut)}
                  </span>
                  {x.piece_libelle && <span className="cl-muted"> · pièce : {x.piece_libelle}</span>}
                </li>
              ))}
            </ul>
          )}
        </Bloc>

        <Bloc titre="Compte">
          <p>
            Reste dû : <strong className="cl-data">{formatEur(s.compte.total_du)}</strong> TTC
          </p>
          {s.compte.factures_ouvertes.length > 0 && (
            <ul className="cl-liste">
              {s.compte.factures_ouvertes.map((f) => (
                <li key={f.numero}>
                  <span className="cl-data">{f.numero}</span> · {formatEur(f.ttc)} TTC · échue le{' '}
                  {formatDateCourte(f.echeance)}
                  {f.jours_retard > 0 && <span className="cl-retard"> · {f.jours_retard} j de retard</span>}
                  <span className="cl-muted"> · {f.relances} relance(s)</span>
                </li>
              ))}
            </ul>
          )}
          {s.compte.devis.length > 0 && (
            <>
              <h4>Devis</h4>
              <ul className="cl-liste">
                {s.compte.devis.map((d) => (
                  <li key={d.devis_id}>
                    {d.objet} · {formatEur(d.montant_ht)} HT <span className="cl-tag">{label(d.statut)}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </Bloc>

        <Bloc titre={`Contrats${actifs.length ? ` (${actifs.length} actif${actifs.length > 1 ? 's' : ''})` : ''}`}>
          {s.contrats.length === 0 ? (
            <p className="cl-muted">Aucun contrat : interventions facturées au tarif hors contrat.</p>
          ) : (
            <ul className="cl-liste">
              {s.contrats.map((k) => (
                <li key={k.contrat_id}>
                  <strong>{k.formule}</strong> · {label(k.statut)}
                  {k.date_fin && <> · jusqu'au {formatDateCourte(k.date_fin)}</>}
                  {k.prix_annuel_ht !== null && <> · {formatEur(k.prix_annuel_ht)} HT/an</>}
                  <span className="cl-muted"> · {label(k.reconduction)}</span>
                </li>
              ))}
            </ul>
          )}
        </Bloc>

        <Bloc titre={`Équipements (${s.equipements.length})`}>
          <ul className="cl-liste">
            {s.equipements.map((e) => (
              <li key={e.equipement_id}>
                {e.type} {e.marque} {e.modele}
                <span className="cl-muted">
                  {' '}
                  · {e.contrat_id ? 'sous contrat' : 'hors contrat'}
                  {e.localisation ? ` · ${e.localisation}` : ''}
                </span>
              </li>
            ))}
          </ul>
          {s.controles_fluides.some((x) => x.statut === 'en_retard' || x.statut === 'jamais') && (
            <p className="cl-alerte">
              Contrôle d'étanchéité à faire :{' '}
              {s.controles_fluides.filter((x) => x.statut === 'en_retard' || x.statut === 'jamais').length}{' '}
              équipement(s).
            </p>
          )}
        </Bloc>

        {s.actions_en_cours.length > 0 && (
          <Bloc titre="En attente dans le cockpit">
            <ul className="cl-liste">
              {s.actions_en_cours.map((a) => (
                <li key={a.id}>
                  <span className="cl-tag">{FILE_LABELS[a.file]}</span> {a.titre} · {formatEur(a.montant_eur)}
                </li>
              ))}
            </ul>
          </Bloc>
        )}

        <Bloc titre="Dernières interventions">
          {s.interventions_recentes.length === 0 ? (
            <p className="cl-muted">Aucune intervention réalisée.</p>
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
      </div>
    </article>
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
