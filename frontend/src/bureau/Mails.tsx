import { useEffect, useState } from "react";
import { get, post } from "../api";
import type { AgentReply, OutboxMessage } from "../types";
import { newSessionId } from "./session";
import { label } from "../labels";

type DemoEmail = {
  id: string;
  thread: string;
  boite: string;
  date: string;
  de: string;
  objet: string;
  corps: string;
  client_id: string;
  client_nom: string;
  site: "Paris" | "Lyon";
};

const dateFr = (iso: string) =>
  new Date(iso).toLocaleString("fr-FR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

function MailCard({ mail }: { mail: DemoEmail }) {
  const [brouillon, setBrouillon] = useState<string | null>(null);
  const [outils, setOutils] = useState<string[]>([]);
  const [escalade, setEscalade] = useState(false);
  const [etat, setEtat] = useState<"repos" | "redaction" | "envoi">("repos");
  const [resultat, setResultat] = useState<OutboxMessage | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  const preparer = async () => {
    setEtat("redaction");
    setErreur(null);
    setResultat(null);
    try {
      const r = await post<AgentReply>("/api/agent", {
        session_id: newSessionId(`mail-${mail.id}`),
        message: `Objet : ${mail.objet}\n\n${mail.corps}`,
        client_id: mail.client_id,
        canal: "email",
      });
      setBrouillon(r.reponse);
      setOutils(r.outils_appeles);
      setEscalade(r.escalade);
    } catch {
      setErreur("Le brouillon n'a pas pu être préparé. Réessayez.");
    } finally {
      setEtat("repos");
    }
  };

  const envoyer = async () => {
    if (!brouillon?.trim()) return;
    setEtat("envoi");
    setErreur(null);
    try {
      setResultat(await post<OutboxMessage>(`/api/demo/emails/${encodeURIComponent(mail.id)}/reply`, { corps: brouillon }));
    } catch {
      setErreur("L'envoi a échoué. Réessayez.");
    } finally {
      setEtat("repos");
    }
  };

  return (
    <article className="ag-mail">
      <header className="ag-mail-tete">
        <span className="ag-badge">{mail.boite.startsWith("sav-lyon") ? "SAV Lyon" : "SAV Paris"}</span>
        <span className="ag-mail-date">{dateFr(mail.date)}</span>
      </header>
      <h3 className="ag-mail-objet">{mail.objet}</h3>
      <p className="ag-mail-de">
        {mail.client_nom} · {mail.de}
      </p>
      <blockquote className="ag-mail-corps">{mail.corps}</blockquote>

      {brouillon === null ? (
        <button type="button" className="ag-btn ag-primaire" onClick={preparer} disabled={etat !== "repos"}>
          {etat === "redaction" ? "Rédaction en cours…" : "Préparer la réponse"}
        </button>
      ) : (
        <div className="ag-brouillon">
          <label className="ag-brouillon-label" htmlFor={`rep-${mail.id}`}>
            Réponse proposée (modifiable)
          </label>
          <textarea
            id={`rep-${mail.id}`}
            className="ag-textarea"
            value={brouillon}
            onChange={(e) => setBrouillon(e.target.value)}
            rows={8}
            disabled={etat !== "repos" || resultat !== null}
          />
          {escalade && <p className="ag-escalade">Un conseiller a aussi été prévenu.</p>}
          {outils.length > 0 && (
            <p className="ag-outils">
              <span className="ag-outils-titre">Vérifié dans les données :</span>{" "}
              {[...new Set(outils)].map((o) => label(o)).join(" · ")}
            </p>
          )}
          {resultat === null && (
            <div className="ag-actions">
              <button
                type="button"
                className="ag-btn ag-primaire"
                onClick={envoyer}
                disabled={etat !== "repos" || !brouillon.trim()}
              >
                {etat === "envoi" ? "Envoi…" : "Valider et envoyer"}
              </button>
              <button type="button" className="ag-btn" onClick={preparer} disabled={etat !== "repos"}>
                Rédiger à nouveau
              </button>
            </div>
          )}
        </div>
      )}

      {resultat &&
        (resultat.livre ? (
          <p className="ag-ok">Mode démo : envoyé à {resultat.destinataire_demo} (et non au client).</p>
        ) : (
          <p className="ag-warn">
            Non envoyé : {resultat.erreur ?? "canal non configuré"}. Le message est enregistré dans l'historique
            d'envoi.
          </p>
        ))}
      {erreur && <p className="ag-warn">{erreur}</p>}
    </article>
  );
}

export default function Mails() {
  const [mails, setMails] = useState<DemoEmail[] | null>(null);
  const [erreur, setErreur] = useState(false);

  useEffect(() => {
    get<DemoEmail[]>("/api/demo/emails")
      .then(setMails)
      .catch(() => setErreur(true));
  }, []);

  if (erreur) return <p className="ag-warn">Les mails n'ont pas pu être chargés.</p>;
  if (!mails) return <p className="ag-muted">Chargement des mails…</p>;

  return (
    <section className="ag-mails" aria-label="Mails clients">
      <p className="ag-muted">
        Vrais mails de relance reçus sur les boîtes SAV de Paris et de Lyon. L'agent prépare la réponse avec les
        données du dossier ; vous la relisez avant l'envoi.
      </p>
      {mails.map((m) => (
        <MailCard key={m.id} mail={m} />
      ))}
    </section>
  );
}
