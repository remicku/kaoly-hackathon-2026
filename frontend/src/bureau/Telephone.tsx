import { useEffect, useRef, useState } from "react";
import type { Call, Device } from "@twilio/voice-sdk";
import { get } from "../api";
import "./telephone.css";

interface VoiceConfig {
  numero: string | null;
  navigateur: boolean;
  clients_exemples: { nom: string; site: string }[];
}

type Etat = "repos" | "connexion" | "en_ligne" | "raccroche";

function messageErreur(e: unknown): string {
  const err = e as { code?: number; name?: string } | null;
  if (err?.code === 31401 || err?.code === 31208 || err?.name === "NotAllowedError") {
    return "Micro bloqué : autorisez-le pour ce site, puis rappelez.";
  }
  return "L'appel n'a pas abouti. Réessayez dans un instant.";
}

const chrono = (s: number) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

function IconeCombine() {
  return (
    <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true">
      <path
        fill="currentColor"
        d="M6.6 10.8a15.1 15.1 0 0 0 6.6 6.6l2.2-2.2c.3-.3.7-.4 1-.2 1.1.4 2.3.6 3.6.6.6 0 1 .4 1 1V20c0 .6-.4 1-1 1A17 17 0 0 1 3 4c0-.6.4-1 1-1h3.5c.6 0 1 .4 1 1 0 1.3.2 2.5.6 3.6.1.3 0 .7-.2 1z"
      />
    </svg>
  );
}

/** Téléphone flottant : la ligne de débordement, appelable depuis le navigateur. */
export default function Telephone() {
  const [config, setConfig] = useState<VoiceConfig | null>(null);
  const [ouvert, setOuvert] = useState(false);
  const [etat, setEtat] = useState<Etat>("repos");
  const [erreur, setErreur] = useState<string | null>(null);
  const [secondes, setSecondes] = useState(0);
  const [heure, setHeure] = useState(() => new Date());
  const device = useRef<Device | null>(null);
  const call = useRef<Call | null>(null);

  useEffect(() => {
    get<VoiceConfig>("/api/voice/config").then(setConfig, () => setConfig(null));
    return () => {
      call.current?.disconnect();
      device.current?.destroy();
    };
  }, []);

  useEffect(() => {
    const t = window.setInterval(() => setHeure(new Date()), 15000);
    return () => window.clearInterval(t);
  }, []);

  useEffect(() => {
    if (etat !== "en_ligne") return;
    const t = window.setInterval(() => setSecondes((s) => s + 1), 1000);
    return () => window.clearInterval(t);
  }, [etat]);

  if (!config || (!config.numero && !config.navigateur)) return null;

  const fin = () => {
    call.current = null;
    device.current?.destroy();
    device.current = null;
    setEtat("raccroche");
  };

  const appeler = async () => {
    setErreur(null);
    setEtat("connexion");
    try {
      const [{ Device }, { token }] = await Promise.all([
        import("@twilio/voice-sdk"),
        get<{ token: string }>("/api/voice/token"),
      ]);
      const d = new Device(token);
      device.current = d;
      d.on("error", (e: unknown) => {
        setErreur(messageErreur(e));
        fin();
      });
      const c = await d.connect();
      call.current = c;
      c.on("accept", () => {
        setSecondes(0);
        setEtat("en_ligne");
      });
      c.on("disconnect", fin);
      c.on("cancel", fin);
      c.on("reject", fin);
      c.on("error", (e: unknown) => setErreur(messageErreur(e)));
    } catch (e) {
      setErreur(messageErreur(e));
      fin();
    }
  };

  const raccrocher = () => {
    call.current?.disconnect();
    fin();
  };

  const enCours = etat === "connexion" || etat === "en_ligne";
  const exemple = config.clients_exemples[0];
  const sousTitre =
    etat === "connexion"
      ? "Appel en cours…"
      : etat === "en_ligne"
        ? chrono(secondes)
        : etat === "raccroche"
          ? "Appel terminé"
          : "Ligne de débordement";

  return (
    <div className="tel-zone">
      {ouvert && (
        <section className="tel" aria-label="Téléphone">
          <div className="tel-ecran">
            <div className="tel-barre" aria-hidden="true">
              <span>{heure.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}</span>
              <span className="tel-encoche" />
              <span className="tel-reseau">
                <i />
                <i />
                <i />
                <i />
              </span>
            </div>

            <div className={`tel-contact${etat === "en_ligne" ? " tel-contact-live" : ""}`}>
              <div className="tel-avatar" aria-hidden="true">
                B
              </div>
              <p className="tel-nom">Accueil Brévane</p>
              <p className="tel-sous" aria-live="polite">
                {sousTitre}
              </p>
              {config.numero && (
                <a className="tel-numero" href={`tel:${config.numero}`}>
                  {config.numero}
                </a>
              )}
            </div>

            <div className="tel-info">
              {erreur ? (
                <p className="tel-erreur" role="alert">
                  {erreur}
                </p>
              ) : exemple && !enCours ? (
                <p>
                  Présentez-vous, par exemple : « {exemple.nom}, {exemple.site} ». L'appel apparaît ensuite dans
                  Rappels.
                </p>
              ) : enCours ? (
                <p>Parlez normalement, l'assistant vous écoute.</p>
              ) : null}
            </div>

            <div className="tel-commandes">
              {config.navigateur ? (
                enCours ? (
                  <button type="button" className="tel-rond tel-raccrocher" onClick={raccrocher}>
                    <IconeCombine />
                    <span className="tel-legende">Raccrocher</span>
                  </button>
                ) : (
                  <button type="button" className="tel-rond tel-appeler" onClick={appeler}>
                    <IconeCombine />
                    <span className="tel-legende">Appeler</span>
                  </button>
                )
              ) : (
                <p className="tel-sous">Appelez le numéro ci-dessus.</p>
              )}
            </div>
            <span className="tel-home" aria-hidden="true" />
          </div>
        </section>
      )}

      <button
        type="button"
        className={`tel-lanceur${enCours ? " tel-lanceur-live" : ""}`}
        aria-expanded={ouvert}
        aria-label={ouvert ? "Fermer le téléphone" : "Ouvrir le téléphone"}
        onClick={() => setOuvert((o) => !o)}
      >
        {ouvert ? <span className="tel-croix" aria-hidden="true">×</span> : <IconeCombine />}
      </button>
    </div>
  );
}
