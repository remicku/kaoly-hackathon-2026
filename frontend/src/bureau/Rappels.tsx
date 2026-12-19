import type { Rappel } from "../types";
import { CLIENT_QUOTE_LABELS, ORIGINE_LABELS, RAPPEL_LABELS, label } from "../labels";

const eur = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });
const heure = (iso: string) => new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
const duree = (s: number | null) => (s === null ? null : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`);

function CarteRappel({ r, onTraite }: { r: Rappel; onTraite: (id: string) => void }) {
  const d = duree(r.duree_s);
  return (
    <article className={`ag-mail ag-rappel ag-rappel-${r.statut}`}>
      <header className="ag-mail-tete">
        <span className="ag-badge">{RAPPEL_LABELS[r.statut] ?? label(r.statut)}</span>
        <span className="ag-mail-date">
          {heure(r.debut)}
          {d ? ` · ${d}` : ""} · {ORIGINE_LABELS[r.origine] ?? label(r.origine)}
        </span>
      </header>
      <h3 className="ag-mail-objet">
        {r.client ? `${r.client.nom} (${r.client.site})` : "Client non identifié"}
      </h3>
      {r.numero && <p className="ag-mail-de">Appel du {r.numero}</p>}

      {r.statut === "en_cours" ? (
        <p className="ag-muted">L'IA est en ligne avec le client.</p>
      ) : r.recap === null ? (
        <p className="ag-muted">Récap en cours de rédaction…</p>
      ) : (
        <>
          {r.motif && (
            <p className="ag-rappel-motif">
              <strong>Motif :</strong> {r.motif}
            </p>
          )}
          <p className="ag-rappel-recap">{r.recap}</p>
        </>
      )}

      {r.devis && (
        <a className="ag-devis" href={`/devis/${r.devis.id}`} target="_blank" rel="noreferrer">
          <span className="ag-devis-titre">
            Devis préparé {r.devis.id}
            {r.devis.estimation ? " · estimation" : ""}
          </span>
          <span className="ag-devis-montant">
            {eur.format(r.devis.total_ht)} HT · {eur.format(r.devis.total_ttc)} TTC
          </span>
          <span className="ag-devis-statut">{CLIENT_QUOTE_LABELS[r.devis.statut] ?? label(r.devis.statut)}</span>
          <span className="ag-devis-lien">Voir le devis</span>
        </a>
      )}
      {r.ticket && <p className="ag-escalade">Ticket ouvert · référence {r.ticket}</p>}

      {r.transcription.length > 0 && (
        <details className="ag-transcription">
          <summary>Transcription ({r.transcription.length} répliques)</summary>
          <ol>
            {r.transcription.map((x, i) => (
              <li key={i} className={`ag-replique ag-replique-${x.auteur}`}>
                <span className="ag-replique-auteur">{x.auteur === "ia" ? "IA" : "Client"} :</span> {x.texte}
              </li>
            ))}
          </ol>
        </details>
      )}

      {r.statut !== "traite" && (
        <div className="ag-actions">
          {r.numero && (
            <a className="ag-btn ag-primaire" href={`tel:${r.numero}`}>
              Rappeler
            </a>
          )}
          {r.statut === "a_rappeler" && (
            <button type="button" className="ag-btn" onClick={() => onTraite(r.id)}>
              Marquer comme traité
            </button>
          )}
        </div>
      )}
    </article>
  );
}

export default function Rappels({
  rappels,
  erreur,
  onTraite,
}: {
  rappels: Rappel[] | null;
  erreur: boolean;
  onTraite: (id: string) => void;
}) {
  if (erreur && !rappels) return <p className="ag-warn">La file des rappels n'a pas pu être chargée.</p>;
  if (!rappels) return <p className="ag-muted">Chargement des rappels…</p>;
  return (
    <section className="ag-mails" aria-label="Rappels">
      <p className="ag-muted">
        Quand tous les conseillers sont pris, l'IA décroche, note la demande et prépare le devis si besoin. Chaque
        appel arrive ici, à rappeler.
      </p>
      {rappels.length === 0 && <p className="ag-vide">Aucun appel pris par l'IA pour l'instant.</p>}
      {rappels.map((r) => (
        <CarteRappel key={r.id} r={r} onTraite={onTraite} />
      ))}
    </section>
  );
}
