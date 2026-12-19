import { useEffect, useState } from 'react'
import { ApiError, get, post } from '../api'
import { formatDateCourte, formatEur } from '../format'
import { label } from '../labels'
import type { Action, ActionRules, FileAction, OutboxMessage } from '../types'

const MONTANT: Record<FileAction, string> = {
  factures: 'Montant attendu HT',
  recouvrement: 'Reste dû TTC',
  renouvellements: 'Prix annuel HT',
  devis: 'Montant du devis HT',
  relances: 'Montant du devis HT',
}

const ECHEANCE: Record<FileAction, string> = {
  factures: 'À facturer avant le',
  recouvrement: 'Échue le',
  renouvellements: 'Renouvellement le',
  devis: 'À envoyer avant le',
  relances: 'À relancer le',
}

const SOURCE: Record<string, string> = {
  facture: 'Facture',
  contrat: 'Contrat',
  intervention: 'Intervention',
  devis: 'Devis',
  fichier: 'Fichier',
  page: 'Page',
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
      .then(setRules)
      .catch((e: Error) => setErreur(e.message))
  }, [action.id])

  const preparer = async () => {
    setBusy('draft')
    setErreur(null)
    try {
      const a = await post<Action>(`/api/actions/${encodeURIComponent(action.id)}/draft`)
      setMessage(a.message ?? '')
    } catch (e) {
      setErreur(e instanceof ApiError ? e.message : 'La préparation du message a échoué.')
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
      setErreur(e instanceof ApiError ? e.message : "L'envoi a échoué.")
    } finally {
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
      setErreur(e instanceof ApiError ? e.message : "L'action n'a pas pu être ignorée.")
      setBusy(null)
    }
  }

  const validation = rules?.validation_requise ?? null
  const peutEnvoyer = message.trim() !== '' && (!validation || validePar.trim() !== '') && busy === null
  const client = action.client

  return (
    <article className="co-detail" aria-labelledby="co-detail-titre">
      <header className="co-detail-tete">
        <p className="co-detail-client">
          <strong>{client.nom}</strong>
          {client.enseigne && client.enseigne !== client.nom && <span className="muted"> · {client.enseigne}</span>}
          <span className="tag">{client.site}</span>
        </p>
        <h2 id="co-detail-titre">{action.titre}</h2>
      </header>

      <dl className="co-chiffres">
        <div>
          <dt>{MONTANT[action.file]}</dt>
          <dd className="co-montant data">{formatEur(action.montant_eur)}</dd>
        </div>
        {action.echeance && (
          <div>
            <dt>{ECHEANCE[action.file]}</dt>
            <dd className="data">
              {formatDateCourte(action.echeance)}
              {rules?.jours_retard ? <span className="co-retard"> · {rules.jours_retard} jours de retard</span> : null}
            </dd>
          </div>
        )}
        {rules?.palier && (
          <div>
            <dt>Palier de relance</dt>
            <dd>
              <span className={`tag ${rules.palier === 'mise_en_demeure' ? 'tag-alerte' : 'tag-attente'}`}>
                {label(rules.palier)}
              </span>
            </dd>
          </div>
        )}
      </dl>

      <p className="co-raison">{action.raison}</p>

      <ul className="co-sources" aria-label="Sources dans les données">
        {Object.entries(action.sources).map(([k, v]) => (
          <li key={k}>
            <span className="muted">{SOURCE[k] ?? label(k)}</span> <span className="data">{v}</span>
          </li>
        ))}
      </ul>

      {envoi ? (
        <div className={`co-resultat ${envoi.livre ? 'co-resultat-ok' : 'co-resultat-ko'}`} role="status">
          {envoi.livre ? (
            <>
              <p>
                <strong>Envoyé.</strong> Mode démo : envoyé à <span className="data">{envoi.destinataire_demo}</span>.
              </p>
              <p className="muted">Destinataire réel ({envoi.destinataire_prevu}) non contacté.</p>
              <button type="button" className="btn btn-primary" onClick={onNext}>
                Action suivante
              </button>
            </>
          ) : (
            <>
              <p>
                <strong>Non envoyé :</strong> {envoi.erreur}.
              </p>
              <p className="muted">Le message est gardé dans l'historique ; l'action reste à faire.</p>
              <button type="button" className="btn" onClick={() => setEnvoi(null)}>
                Revenir au message
              </button>
            </>
          )}
        </div>
      ) : (
        <div className="co-redaction">
          <div className="co-redaction-tete">
            <label htmlFor="co-message">Message au client</label>
            <button type="button" className="btn" onClick={preparer} disabled={busy !== null}>
              {busy === 'draft' ? 'Rédaction en cours…' : message ? 'Préparer à nouveau' : 'Préparer le message'}
            </button>
          </div>
          <textarea
            id="co-message"
            className="co-message"
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Cliquez sur « Préparer le message » : l'IA rédige avec les seuls chiffres du moteur. Vous pouvez tout modifier avant l'envoi."
            rows={10}
          />

          {validation && (
            <div className="co-validation">
              <p>
                <strong>Validation humaine obligatoire</strong> ({validation}). Ce message ne part qu'avec votre nom.
              </p>
              <label htmlFor="co-valide-par">Validé par</label>
              <input
                id="co-valide-par"
                className="co-input"
                value={validePar}
                onChange={(e) => setValidePar(e.target.value)}
                placeholder="Votre nom"
                autoComplete="name"
              />
            </div>
          )}

          <div className="co-boutons">
            <button type="button" className="btn btn-primary" onClick={envoyer} disabled={!peutEnvoyer}>
              {busy === 'send' ? 'Envoi…' : 'Valider et envoyer'}
            </button>
            <button type="button" className="btn" onClick={ignorer} disabled={busy !== null}>
              {busy === 'ignore' ? '…' : 'Ignorer'}
            </button>
            <span className="muted co-dest">
              Destinataire réel : {rules?.destinataire_prevu ?? 'adresse inconnue'} · en démo, envoi à l'adresse de
              démonstration
            </span>
          </div>
        </div>
      )}

      {erreur && (
        <p className="co-erreur" role="alert">
          {erreur}
        </p>
      )}
    </article>
  )
}
