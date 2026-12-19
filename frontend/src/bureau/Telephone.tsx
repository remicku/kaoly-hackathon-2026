import { useEffect, useRef, useState } from "react";
import type { Call, Device } from "@twilio/voice-sdk";
import type Vapi from "@vapi-ai/web";
import { get } from "../api";
import "./telephone.css";

interface VoiceConfig {
  numero: string | null;
  navigateur: boolean;
  vapi: { public_key: string; assistant_id: string } | null; // appel navigateur par Vapi, sinon Twilio
  clients_exemples: { nom: string; site: string }[];
}

type Etat = "repos" | "connexion" | "en_ligne" | "raccroche";

function messageErreur(e: unknown): string {
  const err = e as { code?: number; name?: string } | null;
  if (err?.code === 31401 || err?.code === 31208 || err?.name === "NotAllowedError") {
    return "Microphone blocked: allow it for this site, then call again.";
  }
  return "The call did not go through. Try again in a moment.";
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
  const vapi = useRef<Vapi | null>(null);

  useEffect(() => {
    get<VoiceConfig>("/api/voice/config").then(setConfig, () => setConfig(null));
    return () => {
      call.current?.disconnect();
      device.current?.destroy();
      vapi.current?.stop();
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
    vapi.current = null;
    device.current?.destroy();
    device.current = null;
    setEtat("raccroche");
  };

  const appeler = async () => {
    setErreur(null);
    setEtat("connexion");
    try {
      if (config.vapi) {
        // Le SDK est publié en CommonJS : une fois compilé, l'import renvoie { default: { default: Vapi } }.
        const mod = await import("@vapi-ai/web");
        const exp = mod.default as unknown as typeof Vapi | { default: typeof Vapi };
        const VapiClient = "default" in exp ? exp.default : exp;
        const v = new VapiClient(config.vapi.public_key);
        vapi.current = v;
        v.on("call-start", () => {
          setSecondes(0);
          setEtat("en_ligne");
        });
        v.on("call-end", fin);
        v.on("error", (e: unknown) => {
          console.error("[telephone] Vapi error", e);
          setErreur(messageErreur(e));
          v.stop();
          fin();
        });
        await v.start(config.vapi.assistant_id);
        return;
      }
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
      console.error("[telephone] call failed", e);
      setErreur(messageErreur(e));
      fin();
    }
  };

  const raccrocher = () => {
    call.current?.disconnect();
    vapi.current?.stop();
    fin();
  };

  const enCours = etat === "connexion" || etat === "en_ligne";
  const exemple = config.clients_exemples[0];
  const sousTitre =
    etat === "connexion"
      ? "Calling…"
      : etat === "en_ligne"
        ? chrono(secondes)
        : etat === "raccroche"
          ? "Call ended"
          : "Overflow line";

  return (
    <div className="tel-zone">
      {ouvert && (
        <section className="tel" aria-label="Phone">
          <div className="tel-ecran">
            <div className="tel-barre" aria-hidden="true">
              <span>{heure.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}</span>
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
              <p className="tel-nom">Brévane front desk</p>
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
                  Introduce yourself, for example: "{exemple.nom}, {exemple.site}". The call then shows up in Call-backs.
                </p>
              ) : enCours ? (
                <p>Speak normally, the assistant is listening.</p>
              ) : null}
            </div>

            <div className="tel-commandes">
              {config.navigateur ? (
                enCours ? (
                  <button type="button" className="tel-rond tel-raccrocher" onClick={raccrocher}>
                    <IconeCombine />
                    <span className="tel-legende">Hang up</span>
                  </button>
                ) : (
                  <button type="button" className="tel-rond tel-appeler" onClick={appeler}>
                    <IconeCombine />
                    <span className="tel-legende">Call</span>
                  </button>
                )
              ) : (
                <p className="tel-sous">Call the number above.</p>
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
        aria-label={ouvert ? "Close the phone" : "Open the phone"}
        onClick={() => setOuvert((o) => !o)}
      >
        {ouvert ? <span className="tel-croix" aria-hidden="true">×</span> : <IconeCombine />}
      </button>
    </div>
  );
}
