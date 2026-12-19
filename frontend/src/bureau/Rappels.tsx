import { useState } from 'react'
import { dateHeure, formatEur, quand } from '../format'
import { ORIGINE_LABELS, RAPPEL_LABELS, label } from '../labels'
import type { Rappel } from '../types'
import { Avatar, LigneBoite, Squelette, Vide, Vue } from '../ui'

const duree = (s: number | null) => (s === null ? null : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`)
const nomDe = (r: Rappel) => r.client?.nom ?? r.numero ?? 'Numéro masqué'

function Detail({ r, onTraite }: { r: Rappel; onTraite: (id: string) => void }) {
  const d = duree(r.duree_s)
  return (
    <article className="fil">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1>{r.motif ?? (r.statut === 'en_cours' ? 'Appel en cours' : 'Appel entrant')}</h1>
          <p className="fil-sous">
            <span>{r.client ? r.client.nom : 'Client non identifié'}</span>
            {r.client && <span className="tag">{r.client.site}</span>}
            <span className={`tag tag-${r.statut}`}>{RAPPEL_LABELS[r.statut] ?? label(r.statut)}</span>
          </p>
        </div>
        {r.statut !== 'traite' && (
          <div className="fil-actions">
            {r.statut === 'a_rappeler' && (
              <button type="button" className="btn" onClick={() => onTraite(r.id)}>
                Marquer comme traité
              </button>
            )}
            {r.numero && (
              <a className="btn btn-primaire" href={`tel:${r.numero}`}>
                Rappeler
              </a>
            )}
          </div>
        )}
      </header>

      <div className="fil-corps">
        <section className="message">
          <header className="message-tete">
            <Avatar nom="Accueil téléphonique" />
            <div className="message-qui">
              <strong>Accueil téléphonique</strong>
              <span>
                {r.numero ? `Appel du ${r.numero}` : 'Numéro masqué'}, {ORIGINE_LABELS[r.origine] ?? label(r.origine)}
                {d ? `, ${d}` : ''}
              </span>
            </div>
            <time className="message-date">{dateHeure(r.debut)}</time>
          </header>
          {r.statut === 'en_cours' ? (
            <p className="message-texte attente">L'assistant est en ligne avec le client.</p>
          ) : r.recap === null ? (
            <p className="message-texte attente">Récapitulatif en cours de rédaction.</p>
          ) : (
            <p className="message-texte">{r.recap}</p>
          )}

          {r.devis && (
            <a className="piece" href={`/devis/${r.devis.id}`} target="_blank" rel="noreferrer">
              <span className="piece-type">Devis</span>
              <span className="piece-corps">
                <strong>
                  {r.devis.id}
                  {r.devis.estimation ? ' (estimation)' : ''}
                </strong>
                <span>
                  {formatEur(r.devis.total_ht)} HT, {formatEur(r.devis.total_ttc)} TTC
                </span>
              </span>
              <span className="tag">{label(r.devis.statut)}</span>
            </a>
          )}
          {r.ticket && <p className="note">Transmis à un conseiller, ticket {r.ticket}.</p>}
        </section>

        {r.transcription.length > 0 && (
          <section className="transcription" aria-label="Transcription">
            <h2 className="intertitre">Transcription</h2>
            <ol>
              {r.transcription.map((x, i) => (
                <li key={i} className={`bulle bulle-${x.auteur}`}>
                  <span className="bulle-auteur">{x.auteur === 'ia' ? 'Assistant' : 'Client'}</span>
                  <span className="bulle-texte">{x.texte}</span>
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>
    </article>
  )
}

type Props = { rappels: Rappel[] | null; erreur: boolean; onTraite: (id: string) => void }

export default function Rappels({ rappels, erreur, onTraite }: Props) {
  const [onglet, setOnglet] = useState<'ouverts' | 'traites'>('ouverts')
  const [sel, setSel] = useState<string | null>(null)

  const ouverts = rappels?.filter((r) => r.statut !== 'traite') ?? []
  const traites = rappels?.filter((r) => r.statut === 'traite') ?? []
  const liste = onglet === 'ouverts' ? ouverts : traites
  const courant = liste.find((r) => r.id === sel) ?? liste[0] ?? null

  const changer = (o: 'ouverts' | 'traites') => {
    setOnglet(o)
    setSel(null)
  }

  return (
    <Vue
      ouvert={sel !== null && courant !== null}
      onRetour={() => setSel(null)}
      liste={
        <>
          <header className="liste-tete">
            <h1>Rappels</h1>
            <div className="segments" role="tablist" aria-label="Statut">
              <button type="button" role="tab" aria-selected={onglet === 'ouverts'} onClick={() => changer('ouverts')}>
                À rappeler <span className="segments-n">{ouverts.length}</span>
              </button>
              <button type="button" role="tab" aria-selected={onglet === 'traites'} onClick={() => changer('traites')}>
                Traités <span className="segments-n">{traites.length}</span>
              </button>
            </div>
          </header>
          {erreur && !rappels ? (
            <Vide titre="Les rappels n'ont pas pu être chargés">Nouvel essai automatique dans quelques secondes.</Vide>
          ) : !rappels ? (
            <Squelette />
          ) : liste.length === 0 ? (
            <Vide titre={onglet === 'ouverts' ? 'Aucun appel à rappeler' : 'Aucun appel traité'}>
              {onglet === 'ouverts' ? "Les appels pris quand la ligne est pleine arrivent ici." : null}
            </Vide>
          ) : (
            <div className="liste">
              {liste.map((r) => (
                <LigneBoite
                  key={r.id}
                  active={r.id === courant?.id}
                  onClick={() => setSel(r.id)}
                  l={{
                    id: r.id,
                    nom: nomDe(r),
                    quand: quand(r.debut),
                    objet: r.motif ?? (r.statut === 'en_cours' ? 'Appel en cours' : 'Récapitulatif en préparation'),
                    extrait: r.recap,
                    fort: r.statut === 'a_rappeler',
                    etiquettes: (
                      <>
                        {r.statut === 'en_cours' && <span className="tag tag-en_cours">En ligne</span>}
                        {r.client && <span className="tag">{r.client.site}</span>}
                        {r.devis && <span className="tag">Devis {formatEur(r.devis.total_ht, true)} HT</span>}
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
        courant ? (
          <Detail key={courant.id} r={courant} onTraite={onTraite} />
        ) : (
          <Vide titre="Aucun appel sélectionné" />
        )
      }
    />
  )
}
