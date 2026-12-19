import { useState } from 'react'
import { post } from '../api'
import { dateHeure, quand } from '../format'
import { label } from '../labels'
import type { AgentReply, OutboxMessage } from '../types'
import { Avatar, LigneBoite, Squelette, Vide, Vue } from '../ui'
import { newSessionId } from './session'

export type MailClient = {
  id: string
  thread: string
  boite: string
  date: string
  de: string
  objet: string
  corps: string
  client_id: string
  client_nom: string
  site: 'Paris' | 'Lyon'
}

type Reponse = {
  brouillon: string | null
  outils: string[]
  escalade: boolean
  resultat: OutboxMessage | null
  etat: 'repos' | 'redaction' | 'envoi'
  erreur: string | null
}

const VIDE: Reponse = { brouillon: null, outils: [], escalade: false, resultat: null, etat: 'repos', erreur: null }
const boiteDe = (m: MailClient) => (m.boite.startsWith('sav-lyon') ? 'Service desk Lyon' : 'Service desk Paris')

function Detail({
  mail,
  rep,
  maj,
  onEnvoye,
}: {
  mail: MailClient
  rep: Reponse
  maj: (p: Partial<Reponse>) => void
  onEnvoye: () => void
}) {
  const preparer = async () => {
    maj({ etat: 'redaction', erreur: null })
    try {
      const r = await post<AgentReply>('/api/agent', {
        session_id: newSessionId(`mail-${mail.id}`),
        message: `Objet : ${mail.objet}\n\n${mail.corps}`,
        client_id: mail.client_id,
        canal: 'email',
      })
      maj({ brouillon: r.reponse, outils: r.outils_appeles, escalade: r.escalade, etat: 'repos' })
    } catch {
      maj({ etat: 'repos', erreur: "The draft could not be prepared. Try again." })
    }
  }

  const envoyer = async () => {
    if (!rep.brouillon?.trim()) return
    maj({ etat: 'envoi', erreur: null })
    try {
      const m = await post<OutboxMessage>(`/api/demo/emails/${encodeURIComponent(mail.id)}/reply`, {
        corps: rep.brouillon,
      })
      maj({ resultat: m, etat: 'repos' })
      onEnvoye()
    } catch {
      maj({ etat: 'repos', erreur: "Sending failed. Try again." })
    }
  }

  const occupe = rep.etat !== 'repos'

  return (
    <article className="fil">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1>{mail.objet}</h1>
          <p className="fil-sous">
            <span>{mail.client_nom}</span>
            <span className="tag">{mail.site}</span>
            <span className="tag">{boiteDe(mail)}</span>
          </p>
        </div>
      </header>

      <div className="fil-corps">
        <section className="message">
          <header className="message-tete">
            <Avatar nom={mail.client_nom} />
            <div className="message-qui">
              <strong>{mail.client_nom}</strong>
              <span>{mail.de}</span>
            </div>
            <time className="message-date">{dateHeure(mail.date)}</time>
          </header>
          <p className="message-texte">{mail.corps}</p>
        </section>

        {rep.resultat && (
          <section className="message message-sortant">
            <header className="message-tete">
              <Avatar nom="Brévane" />
              <div className="message-qui">
                <strong>Brévane</strong>
                <span>
                  {rep.resultat.livre
                    ? `Sent to ${rep.resultat.destinataire_demo}`
                    : `Not sent: ${rep.resultat.erreur ?? 'channel not configured'}`}
                </span>
              </div>
              <time className="message-date">{dateHeure(rep.resultat.envoye_le)}</time>
            </header>
            <p className="message-texte">{rep.resultat.corps}</p>
          </section>
        )}
      </div>

      {!rep.resultat?.livre && (
        <div className="redaction">
          <div className="redaction-tete">
            <span>
              To <strong>{mail.de}</strong>
            </span>
            {rep.brouillon !== null && (
              <button type="button" className="lien" onClick={preparer} disabled={occupe}>
                Redraft
              </button>
            )}
          </div>
          {rep.brouillon === null ? (
            <div className="redaction-vide">
              <p>The assistant drafts a reply from the customer's file. You review it before sending.</p>
              <button type="button" className="btn btn-primaire" onClick={preparer} disabled={occupe}>
                {rep.etat === 'redaction' ? 'Drafting…' : 'Prepare reply'}
              </button>
            </div>
          ) : (
            <>
              <textarea
                className="redaction-texte"
                aria-label="Reply"
                value={rep.brouillon}
                onChange={(e) => maj({ brouillon: e.target.value })}
                disabled={occupe}
                rows={9}
              />
              {(rep.outils.length > 0 || rep.escalade) && (
                <div className="redaction-verif">
                  {rep.outils.length > 0 && <span className="redaction-verif-titre">Checked in the file</span>}
                  {[...new Set(rep.outils)].map((o) => (
                    <span key={o} className="tag">
                      {label(o)}
                    </span>
                  ))}
                  {rep.escalade && <span className="tag tag-a_rappeler">Advisor notified</span>}
                </div>
              )}
              <div className="redaction-pied">
                <button
                  type="button"
                  className="btn btn-primaire"
                  onClick={envoyer}
                  disabled={occupe || !rep.brouillon.trim()}
                >
                  {rep.etat === 'envoi' ? 'Sending…' : 'Send'}
                </button>
                <span className="redaction-note">Messages go to the test address.</span>
              </div>
            </>
          )}
          {rep.erreur && (
            <p className="erreur" role="alert">
              {rep.erreur}
            </p>
          )}
        </div>
      )}
    </article>
  )
}

type Props = { mails: MailClient[] | null; erreur: boolean; onEnvoye: () => void }

export default function Mails({ mails, erreur, onEnvoye }: Props) {
  const [sel, setSel] = useState<string | null>(null)
  const [reponses, setReponses] = useState<Record<string, Reponse>>({})

  const courant = mails?.find((m) => m.id === sel) ?? mails?.[0] ?? null
  const maj = (id: string) => (p: Partial<Reponse>) =>
    setReponses((all) => ({ ...all, [id]: { ...(all[id] ?? VIDE), ...p } }))

  return (
    <Vue
      ouvert={sel !== null}
      onRetour={() => setSel(null)}
      liste={
        <>
          <header className="liste-tete">
            <h1>Inbox</h1>
            <p className="liste-sous">Paris and Lyon service inboxes</p>
          </header>
          {erreur ? (
            <Vide titre="E-mails could not be loaded">Reload the page in a moment.</Vide>
          ) : !mails ? (
            <Squelette />
          ) : mails.length === 0 ? (
            <Vide titre="Inbox empty" />
          ) : (
            <div className="liste">
              {mails.map((m) => {
                const envoye = reponses[m.id]?.resultat?.livre
                return (
                  <LigneBoite
                    key={m.id}
                    active={m.id === courant?.id}
                    onClick={() => setSel(m.id)}
                    l={{
                      id: m.id,
                      nom: m.client_nom,
                      quand: quand(m.date),
                      objet: m.objet,
                      extrait: m.corps,
                      fort: !envoye,
                      etiquettes: (
                        <>
                          <span className="tag">{boiteDe(m)}</span>
                          {envoye && <span className="tag tag-traite">Replied</span>}
                          {!envoye && reponses[m.id]?.brouillon && <span className="tag">Draft</span>}
                        </>
                      ),
                    }}
                  />
                )
              })}
            </div>
          )}
        </>
      }
      detail={
        courant ? (
          <Detail
            key={courant.id}
            mail={courant}
            rep={reponses[courant.id] ?? VIDE}
            maj={maj(courant.id)}
            onEnvoye={onEnvoye}
          />
        ) : (
          <Vide titre="No e-mail selected" />
        )
      }
    />
  )
}
