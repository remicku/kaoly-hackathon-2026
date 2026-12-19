import { useEffect, useState } from 'react'
import { get } from '../api'
import { FicheBlocs } from '../clients/ClientsPage'
import { dateHeure, formatEur, quand } from '../format'
import { ORIGINE_LABELS, RAPPEL_LABELS, label } from '../labels'
import { Link } from '../router'
import type { ClientSheet, Rappel } from '../types'
import { Avatar, LigneBoite, Squelette, Vide, Vue } from '../ui'

const duree = (s: number | null) => (s === null ? null : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`)
const nomDe = (r: Rappel) =>
  r.client?.nom ?? r.numero ?? (r.origine === 'navigateur' ? 'Browser call' : 'Hidden number')
/** Numéro à rappeler : celui qui a appelé, sinon celui du client reconnu pendant l'appel (appel navigateur). */
const aComposer = (r: Rappel) => r.numero ?? r.client?.telephone ?? null

/** La fiche du client reconnu pendant l'appel, pour rappeler en ayant tout sous les yeux (une clé par client). */
function FicheAppelant({ clientId }: { clientId: string }) {
  const [fiche, setFiche] = useState<ClientSheet | null>(null)
  const [erreur, setErreur] = useState(false)
  useEffect(() => {
    get<ClientSheet>(`/api/clients/${encodeURIComponent(clientId)}`).then(setFiche, () => setErreur(true))
  }, [clientId])
  return (
    <section className="fiche-appelant" aria-label="Customer file">
      <header className="fiche-appelant-tete">
        <h2 className="intertitre">Customer file</h2>
        <Link to={`/clients/${encodeURIComponent(clientId)}`}>Open the full file</Link>
      </header>
      {erreur ? (
        <p className="note">The customer file could not be loaded.</p>
      ) : !fiche ? (
        <Squelette />
      ) : (
        <FicheBlocs s={fiche} />
      )}
    </section>
  )
}

function Detail({ r, onTraite }: { r: Rappel; onTraite: (id: string) => void }) {
  const d = duree(r.duree_s)
  const tel = aComposer(r)
  return (
    <article className="fil">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1>{r.motif ?? (r.statut === 'en_cours' ? 'Call in progress' : 'Incoming call')}</h1>
          <p className="fil-sous">
            <span>{r.client ? r.client.nom : 'Unidentified customer'}</span>
            {r.client && <span className="tag">{r.client.site}</span>}
            <span className={`tag tag-${r.statut}`}>{RAPPEL_LABELS[r.statut] ?? label(r.statut)}</span>
            {tel && <a className="fil-tel" href={`tel:${tel.replace(/\s/g, '')}`}>{tel}</a>}
            {r.client?.email && <span>{r.client.email}</span>}
          </p>
        </div>
        {r.statut !== 'traite' && (
          <div className="fil-actions">
            {r.statut === 'a_rappeler' && (
              <button type="button" className="btn" onClick={() => onTraite(r.id)}>
                Mark as handled
              </button>
            )}
            {tel && (
              <a className="btn btn-primaire" href={`tel:${tel.replace(/\s/g, '')}`}>
                Call back
              </a>
            )}
          </div>
        )}
      </header>

      <div className="fil-corps">
        <section className="message">
          <header className="message-tete">
            <Avatar nom="Phone desk" />
            <div className="message-qui">
              <strong>Phone desk</strong>
              <span>
                {r.numero ? `Call from ${r.numero}, ` : r.origine === 'telephone' ? 'Hidden number, ' : ''}
                {ORIGINE_LABELS[r.origine] ?? label(r.origine)}
                {d ? `, ${d}` : ''}
              </span>
            </div>
            <time className="message-date">{dateHeure(r.debut)}</time>
          </header>
          {r.statut === 'en_cours' ? (
            <p className="message-texte attente">The assistant is on the line with the customer.</p>
          ) : r.recap === null ? (
            <p className="message-texte attente">Summary being written.</p>
          ) : (
            <p className="message-texte">{r.recap}</p>
          )}

          {r.devis && (
            <a className="piece" href={`/devis/${r.devis.id}`} target="_blank" rel="noreferrer">
              <span className="piece-type">Quote</span>
              <span className="piece-corps">
                <strong>
                  {r.devis.id}
                  {r.devis.estimation ? ' (estimate)' : ''}
                </strong>
                <span>
                  {formatEur(r.devis.total_ht)} excl. VAT, {formatEur(r.devis.total_ttc)} incl. VAT
                </span>
              </span>
              <span className="tag">{label(r.devis.statut)}</span>
            </a>
          )}
          {r.ticket && <p className="note">Passed to an advisor, ticket {r.ticket}.</p>}
          {!tel && r.statut !== 'en_cours' && (
            <p className="note">No number to call back: the caller was not identified during the call.</p>
          )}
        </section>

        {r.client && <FicheAppelant key={r.client.id} clientId={r.client.id} />}

        {r.transcription.length > 0 && (
          <section className="transcription" aria-label="Transcript">
            <h2 className="intertitre">Transcript</h2>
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
            <h1>Call-backs</h1>
            <div className="segments" role="tablist" aria-label="Status">
              <button type="button" role="tab" aria-selected={onglet === 'ouverts'} onClick={() => changer('ouverts')}>
                To call back <span className="segments-n">{ouverts.length}</span>
              </button>
              <button type="button" role="tab" aria-selected={onglet === 'traites'} onClick={() => changer('traites')}>
                Handled <span className="segments-n">{traites.length}</span>
              </button>
            </div>
          </header>
          {erreur && !rappels ? (
            <Vide titre="Call-backs could not be loaded">Retrying automatically in a few seconds.</Vide>
          ) : !rappels ? (
            <Squelette />
          ) : liste.length === 0 ? (
            <Vide titre={onglet === 'ouverts' ? 'No calls to return' : 'No handled calls'}>
              {onglet === 'ouverts' ? "Calls taken while the line is busy land here." : null}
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
                    objet: r.motif ?? (r.statut === 'en_cours' ? 'Call in progress' : 'Summary in progress'),
                    extrait: r.recap,
                    fort: r.statut === 'a_rappeler',
                    etiquettes: (
                      <>
                        {r.statut === 'en_cours' && <span className="tag tag-en_cours">On the line</span>}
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
          <Vide titre="No call selected" />
        )
      }
    />
  )
}
