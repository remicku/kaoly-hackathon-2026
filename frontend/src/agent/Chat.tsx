import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { post } from "../api";
import type { AgentReply, ClientRef, Quote } from "../types";
import { CLIENT_QUOTE_LABELS, label } from "../labels";
import { newSessionId } from "./session";
import { useVoice } from "./useVoice";

export type DemoClient = ClientRef & { situation: string };

type Bulle = {
  id: number;
  auteur: "client" | "agent";
  texte: string;
  outils?: string[];
  escalade?: boolean;
  ticket?: string | null;
  devis?: Quote | null;
  erreur?: boolean;
};

const eur = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });

const SUGGESTIONS = [
  "Bonjour, le technicien arrive quand ?",
  "Combien je vous dois ?",
  "Combien pour changer le compresseur de ma chambre froide ?",
  "Mon devis, vous l'avez envoyé ?",
];

export default function Chat({ client }: { client: DemoClient | null }) {
  const [sessionId] = useState(() => newSessionId("web"));
  const [bulles, setBulles] = useState<Bulle[]>([]);
  const [texte, setTexte] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const envoiRef = useRef(false);
  const seq = useRef(0);
  const finRef = useRef<HTMLDivElement>(null);

  const ajouter = useCallback((b: Omit<Bulle, "id">) => {
    seq.current += 1;
    const id = seq.current;
    setBulles((prev) => [...prev, { ...b, id }]);
  }, []);

  const voixRef = useRef<{ parler: (t: string) => void } | null>(null);

  const envoyer = useCallback(
    async (message: string, parVoix = false) => {
      const m = message.trim();
      if (!m || envoiRef.current) return;
      envoiRef.current = true;
      setEnvoi(true);
      setTexte("");
      ajouter({ auteur: "client", texte: m });
      try {
        const r = await post<AgentReply>("/api/agent", {
          session_id: sessionId,
          message: m,
          client_id: client?.id ?? null,
          canal: "web",
        });
        ajouter({
          auteur: "agent",
          texte: r.reponse,
          outils: r.outils_appeles,
          escalade: r.escalade,
          ticket: r.ticket,
          devis: r.devis,
        });
        if (parVoix) voixRef.current?.parler(r.reponse);
      } catch {
        ajouter({
          auteur: "agent",
          texte: "La réponse n'a pas pu être obtenue. Vérifiez la connexion et réessayez.",
          erreur: true,
        });
      } finally {
        envoiRef.current = false;
        setEnvoi(false);
      }
    },
    [ajouter, client, sessionId],
  );

  const voix = useVoice(useCallback((t: string) => void envoyer(t, true), [envoyer]));
  useEffect(() => {
    voixRef.current = voix;
  }, [voix]);

  useEffect(() => {
    finRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [bulles, envoi]);

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void envoyer(texte);
  };

  return (
    <section className="ag-chat" aria-label="Conversation avec l'agent">
      <p className="ag-chat-contexte">
        {client ? (
          <>
            Vous parlez en tant que <strong>{client.nom}</strong> ({client.site}).
          </>
        ) : (
          <>Appelant inconnu : l'agent va d'abord vous demander qui vous êtes.</>
        )}
      </p>

      <div className="ag-fil" aria-live="polite">
        {bulles.length === 0 && (
          <div className="ag-suggestions">
            <p>Écrivez, parlez au micro, ou essayez :</p>
            {SUGGESTIONS.map((s) => (
              <button key={s} type="button" className="ag-chip" onClick={() => void envoyer(s)} disabled={envoi}>
                {s}
              </button>
            ))}
          </div>
        )}

        {bulles.map((b) => (
          <div key={b.id} className={`ag-bulle ag-${b.auteur}${b.erreur ? " ag-erreur" : ""}`}>
            <p className="ag-texte">{b.texte}</p>

            {b.escalade && (
              <p className="ag-escalade">
                Transmis à un conseiller{b.ticket ? ` · référence ${b.ticket}` : ""}
              </p>
            )}

            {b.devis && (
              <a className="ag-devis" href={`/devis/${b.devis.id}`} target="_blank" rel="noreferrer">
                <span className="ag-devis-titre">
                  Devis {b.devis.id}
                  {b.devis.estimation ? " · estimation" : ""}
                </span>
                <span className="ag-devis-montant">
                  {eur.format(b.devis.total_ht)} HT · {eur.format(b.devis.total_ttc)} TTC
                </span>
                <span className="ag-devis-statut">{CLIENT_QUOTE_LABELS[b.devis.statut] ?? label(b.devis.statut)}</span>
                <span className="ag-devis-lien">Voir le devis</span>
              </a>
            )}

            {b.outils && b.outils.length > 0 && (
              <p className="ag-outils">
                <span className="ag-outils-titre">Vérifié dans les données :</span>{" "}
                {[...new Set(b.outils)].map((o) => label(o)).join(" · ")}
              </p>
            )}
          </div>
        ))}

        {envoi && (
          <div className="ag-bulle ag-agent ag-attente" role="status">
            L'agent consulte le dossier…
          </div>
        )}
        <div ref={finRef} />
      </div>

      <form className="ag-saisie" onSubmit={onSubmit}>
        <label className="ag-sr" htmlFor="ag-message">
          Votre message
        </label>
        <input
          id="ag-message"
          className="ag-input"
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
          placeholder="Votre message…"
          autoComplete="off"
          disabled={envoi}
        />
        {voix.disponible && (
          <button
            type="button"
            className={`ag-btn ag-micro${voix.ecoute ? " ag-micro-actif" : ""}`}
            onClick={voix.ecoute ? voix.arreter : voix.demarrer}
            disabled={envoi}
            aria-pressed={voix.ecoute}
          >
            {voix.ecoute ? "J'écoute… (stop)" : "Parler"}
          </button>
        )}
        <button type="submit" className="ag-btn ag-primaire" disabled={envoi || !texte.trim()}>
          Envoyer
        </button>
      </form>
    </section>
  );
}
