import { useEffect, useState } from "react";
import { get } from "../api";
import Chat from "./Chat";
import type { DemoClient } from "./Chat";
import Mails from "./Mails";
import WhatsappDemo from "./WhatsappDemo";
import "./agent.css";

type Choix = { client: DemoClient | null; cle: string };

export default function AgentPage() {
  const [clients, setClients] = useState<DemoClient[] | null>(null);
  const [erreur, setErreur] = useState(false);
  const [choix, setChoix] = useState<Choix | null>(null);
  const [conversation, setConversation] = useState(0);
  const [onglet, setOnglet] = useState<"conversation" | "mails">("conversation");

  useEffect(() => {
    get<DemoClient[]>("/api/demo/clients")
      .then(setClients)
      .catch(() => setErreur(true));
  }, []);

  const choisir = (client: DemoClient | null) => {
    setChoix({ client, cle: client?.id ?? "inconnu" });
    setConversation((n) => n + 1);
  };

  return (
    <div className="ag-page">
      <header className="ag-entete">
        <h1>Je suis un client</h1>
        <p className="ag-muted">
          Un seul agent répond au téléphone, sur WhatsApp et par mail. Il lit les vraies données Brévane (Paris et
          Lyon) ; les montants, dates et statuts viennent du moteur de règles, jamais de l'IA.
        </p>
      </header>

      <nav className="ag-onglets" aria-label="Canal">
        <button
          type="button"
          className={`ag-onglet${onglet === "conversation" ? " ag-onglet-actif" : ""}`}
          aria-pressed={onglet === "conversation"}
          onClick={() => setOnglet("conversation")}
        >
          Conversation (texte ou voix)
        </button>
        <button
          type="button"
          className={`ag-onglet${onglet === "mails" ? " ag-onglet-actif" : ""}`}
          aria-pressed={onglet === "mails"}
          onClick={() => setOnglet("mails")}
        >
          Mails
        </button>
      </nav>

      {onglet === "mails" ? (
        <Mails />
      ) : (
        <div className="ag-grille">
          <aside className="ag-clients" aria-label="Client à simuler">
            <h2>Qui appelle ?</h2>
            {erreur && <p className="ag-warn">Les clients de démonstration n'ont pas pu être chargés.</p>}
            {!clients && !erreur && <p className="ag-muted">Chargement des clients…</p>}
            {clients?.map((c) => (
              <button
                key={c.id}
                type="button"
                className={`ag-carte${choix?.cle === c.id ? " ag-carte-active" : ""}`}
                aria-pressed={choix?.cle === c.id}
                onClick={() => choisir(c)}
              >
                <span className="ag-carte-tete">
                  <span className="ag-carte-nom">{c.nom}</span>
                  <span className="ag-badge">{c.site}</span>
                </span>
                <span className="ag-carte-situation">{c.situation}</span>
              </button>
            ))}
            {clients && (
              <button
                type="button"
                className={`ag-carte${choix?.cle === "inconnu" ? " ag-carte-active" : ""}`}
                aria-pressed={choix?.cle === "inconnu"}
                onClick={() => choisir(null)}
              >
                <span className="ag-carte-tete">
                  <span className="ag-carte-nom">Appelant inconnu</span>
                </span>
                <span className="ag-carte-situation">Numéro non reconnu : l'agent doit identifier le client.</span>
              </button>
            )}
            <WhatsappDemo />
          </aside>

          <div className="ag-zone">
            {choix ? (
              <>
                <Chat key={`${choix.cle}-${conversation}`} client={choix.client} />
                <button type="button" className="ag-btn ag-nouvelle" onClick={() => setConversation((n) => n + 1)}>
                  Nouvelle conversation
                </button>
              </>
            ) : (
              <p className="ag-vide">Choisissez un client à gauche pour démarrer la conversation.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
