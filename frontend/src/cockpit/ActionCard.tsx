import { useEffect, useState } from 'react'
import { ApiError, get, post } from '../api'
import { dateHeure, formatDateCourte, formatEur, phrase } from '../format'
import { Avatar } from '../ui'
import { label } from '../labels'
import type { Action, ActionRules, FileAction, OutboxMessage } from '../types'

const MONTANT: Record<FileAction, string> = {
  factures: 'Expected amount excl. VAT',
  recouvrement: 'Balance due incl. VAT',
  renouvellements: 'Annual price excl. VAT',
  devis: 'Quote amount excl. VAT',
  relances: 'Quote amount excl. VAT',
}

const ECHEANCE: Record<FileAction, string> = {
  factures: 'Invoice before',
  recouvrement: 'Due on',
  renouvellements: 'Renewal on',
  devis: 'Send before',
  relances: 'Follow up on',
}

const SOURCE: Record<string, string> = {
  facture: 'Invoice',
  contrat: 'Contract',
  formule: 'Plan',
  formule_recommandee: 'Recommended plan',
  intervention: 'Visit',
  devis: 'Quote',
  objet: 'Subject',
  envoye_le: 'Sent on',
  valable_jusqu_au: 'Valid until',
  fichier: 'Source file',
  page: 'Page',
  lignes: 'Line sources',
}

const heure = (iso: string | null) =>
  iso ? new Date(iso).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }) : null

/** Ce que devient une action d'une file automatique : partie, à venir (avec le message exact), ou exclue. */
function EnvoiAuto({ action, rules }: { action: Action; rules: ActionRules | null }) {
  if (action.statut === 'envoye') {
    return (
      <section className="message message-sortant">
        <header className="message-tete">
          <Avatar nom="Brévane" />
          <div className="message-qui">
            <strong>Sent automatically</strong>
            <span>No one had to click: the message below went out on its own.</span>
          </div>
        </header>
        <p className="message-texte">{action.message}</p>
      </section>
    )
  }
  if (action.statut === 'ignore') {
    return (
      <section className="message" role="status">
        <p className="message-texte">
          Excluded from automatic sending. Use “Send automatically again” to put it back in a later batch.
        </p>
      </section>
    )
  }
  const a = rules?.auto
  if (!a) return null
  const quand = a.pret
    ? `Goes out on its own in the next batch${heure(a.prochain_lot) ? `, at ${heure(a.prochain_lot)}` : ''}.`
    : `Scheduled: goes out on its own on ${formatDateCourte(a.envoi_le)}.`
  return (
    <section className="message message-sortant" role="status">
      <header className="message-tete">
        <Avatar nom="Brévane" />
        <div className="message-qui">
          <strong>Automatic message</strong>
          <span>{quand}</span>
        </div>
      </header>
      <p className="message-texte">{`Subject: ${a.objet}\n\n${a.corps}`}</p>
    </section>
  )
}

type Props = {
  action: Action
  onSent: (m: OutboxMessage) => void
  onIgnored: () => void
  onNext: () => void
}

export default function ActionCard({ action, onSent, onIgnored, onNext }: Props) {
  const [rules, setRules] = useState<ActionRules | null>(null)
  const [message, setMessage] = useState(action.message ?? '')
  const [validePar, setValidePar] = useState('')
  const [busy, setBusy] = useState<'draft' | 'send' | 'ignore' | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [envoi, setEnvoi] = useState<OutboxMessage | null>(null)

  useEffect(() => {
    get<ActionRules>(`/api/actions/${encodeURIComponent(action.id)}/rules`)
      .then((r) => {
        setRules(r)
        // Devis préparé par l'IA : le mail fixe est prêt, il ne reste qu'à le valider.
        if (r.modele) setMessage((m) => m || (r.modele ?? ''))
      })
      .catch((e: Error) => setErreur(e.message))
  }, [action.id])

  const preparer = async () => {
    setBusy('draft')
    setErreur(null)
    try {
      const a = await post<Action>(`/api/actions/${encodeURIComponent(action.id)}/draft`)
      setMessage(a.message ?? '')
    } catch (e) {
      setErreur(e instanceof ApiError ? e.message : 'Preparing the message failed.')
    } finally {
      setBusy(null)
    }
  }

  const envoyer = async () => {
    setBusy('send')
    setErreur(null)
    try {
      const m = await post<OutboxMessage>(`/api/actions/${encodeURIComponent(action.id)}/send`, {
        message,
        valide_par: validePar.trim() || null,
      })
      setEnvoi(m)
      onSent(m)
    } catch (e) {
      setErreur(e instanceof ApiError ? e.message : "Sending failed.")
    } finally {
      setBusy(null)
    }
  }

  const restaurer = async () => {
    setBusy('ignore')
    setErreur(null)
    try {
      await post<Action>(`/api/actions/${encodeURIComponent(action.id)}/restore`)
      onIgnored()
    } catch (e) {
      setErreur(e instanceof ApiError ? e.message : 'The action could not be restored.')
      setBusy(null)
    }
  }

  const ignorer = async () => {
    setBusy('ignore')
    setErreur(null)
    try {
      await post<Action>(`/api/actions/${encodeURIComponent(action.id)}/ignore`)
      onIgnored()
    } catch (e) {
      setErreur(e instanceof ApiError ? e.message : "The action could not be ignored.")
      setBusy(null)
    }
  }

  const validation = rules?.validation_requise ?? null
  const peutEnvoyer = message.trim() !== '' && (!validation || validePar.trim() !== '') && busy === null
  const client = action.client
  const auto = rules?.automatique ?? false

  return (
    <article className="fil" aria-labelledby="fil-titre">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1 id="fil-titre">{action.titre}</h1>
          <p className="fil-sous">
            <span>{client.nom}</span>
            {client.enseigne && client.enseigne !== client.nom && <span>{client.enseigne}</span>}
            <span className="tag">{client.site}</span>
            {validation && <span className="tag tag-validation">Approval required</span>}
          </p>
        </div>
        <div className="fil-actions">
          {auto ? (
            action.statut === 'a_faire' ? (
              <button type="button" className="btn" onClick={ignorer} disabled={busy !== null}>
                {busy === 'ignore' ? 'Excluding…' : "Don't send"}
              </button>
            ) : action.statut === 'ignore' ? (
              <button type="button" className="btn" onClick={restaurer} disabled={busy !== null}>
                {busy === 'ignore' ? 'Restoring…' : 'Send automatically again'}
              </button>
            ) : null
          ) : (
            !envoi && (
              <button type="button" className="btn" onClick={ignorer} disabled={busy !== null}>
                {busy === 'ignore' ? 'Ignoring…' : 'Ignore'}
              </button>
            )
          )}
          <button type="button" className="btn" onClick={onNext}>
            Next
          </button>
        </div>
      </header>

      <div className="fil-corps">
        <section className="message">
          <dl className="chiffres">
            <div>
              <dt>{MONTANT[action.file]}</dt>
              <dd className="chiffre-fort">{formatEur(action.montant_eur)}</dd>
            </div>
            {action.echeance && (
              <div>
                <dt>{ECHEANCE[action.file]}</dt>
                <dd>{formatDateCourte(action.echeance)}</dd>
              </div>
            )}
            {rules?.jours_retard ? (
              <div>
                <dt>Overdue</dt>
                <dd className="chiffre-alerte">{rules.jours_retard} days</dd>
              </div>
            ) : null}
            {rules?.palier && (
              <div>
                <dt>Reminder stage</dt>
                <dd>{label(rules.palier)}</dd>
              </div>
            )}
          </dl>
          <p className="message-texte">{phrase(action.raison)}</p>
          {Object.keys(action.sources).length > 0 && (
            <table className="sources">
              <caption>File documents</caption>
              <tbody>
                {Object.entries(action.sources).map(([k, v]) => (
                  <tr key={k}>
                    <th scope="row">{SOURCE[k] ?? label(k)}</th>
                    <td>{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        {auto && <EnvoiAuto action={action} rules={rules} />}
        {(auto || !rules) && erreur && (
          <p className="erreur" role="alert">
            {erreur}
          </p>
        )}

        {envoi && (
          <section className="message message-sortant" role="status">
            <header className="message-tete">
              <Avatar nom="Brévane" />
              <div className="message-qui">
                <strong>{envoi.livre ? 'Message sent' : 'Message not sent'}</strong>
                <span>
                  {envoi.livre ? `Sent to ${envoi.destinataire_demo} by ${label(envoi.canal)}` : envoi.erreur}
                </span>
              </div>
              <time className="message-date">{dateHeure(envoi.envoye_le)}</time>
            </header>
            <p className="message-texte">{envoi.corps}</p>
            <div className="message-pied">
              {envoi.livre ? (
                <button type="button" className="btn btn-primaire" onClick={onNext}>
                  Next action
                </button>
              ) : (
                <button type="button" className="btn" onClick={() => setEnvoi(null)}>
                  Back to the message
                </button>
              )}
            </div>
          </section>
        )}
      </div>

      {!envoi && rules && !auto && (
        <div className="redaction">
          <div className="redaction-tete">
            <span>
              To <strong>{rules?.destinataire_prevu ?? 'unknown recipient'}</strong>
            </span>
            {message && (
              <button type="button" className="lien" onClick={preparer} disabled={busy !== null}>
                {busy === 'draft' ? 'Drafting…' : 'Redraft'}
              </button>
            )}
          </div>
          {!message && busy !== 'draft' ? (
            <div className="redaction-vide">
              <p>The assistant drafts the message using only figures from the file. You can edit everything.</p>
              <button type="button" className="btn btn-primaire" onClick={preparer} disabled={busy !== null}>
                Prepare message
              </button>
            </div>
          ) : (
            <>
              <textarea
                className="redaction-texte"
                aria-label="Message to the customer"
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                disabled={busy === 'draft'}
                placeholder={busy === 'draft' ? 'Drafting…' : undefined}
                rows={9}
              />
              {validation && (
                <div className="redaction-validation">
                  <label htmlFor="valide-par">
                    Approval required ({validation}). Approved by
                  </label>
                  <input
                    id="valide-par"
                    className="champ"
                    value={validePar}
                    onChange={(e) => setValidePar(e.target.value)}
                    placeholder="Your name"
                    autoComplete="name"
                  />
                </div>
              )}
              <div className="redaction-pied">
                <button type="button" className="btn btn-primaire" onClick={envoyer} disabled={!peutEnvoyer}>
                  {busy === 'send' ? 'Sending…' : validation ? 'Approve and send' : 'Send'}
                </button>
                <span className="redaction-note">Messages go to the test address.</span>
              </div>
            </>
          )}
          {erreur && (
            <p className="erreur" role="alert">
              {erreur}
            </p>
          )}
        </div>
      )}
    </article>
  )
}
