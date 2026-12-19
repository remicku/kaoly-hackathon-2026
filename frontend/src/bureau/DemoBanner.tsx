import { useEffect, useRef, useState } from "react";
import type { Call, Device } from "@twilio/voice-sdk";
import { get } from "../api";

interface VoiceConfig {
  numero: string | null;
  navigateur: boolean;
  clients_exemples: { nom: string; site: string }[];
}

type Etat = "repos" | "connexion" | "en_ligne" | "raccroche";
const ETAT_LABELS: Record<Etat, string> = {
  repos: "",
  connexion: "Connexion…",
  en_ligne: "En ligne",
  raccroche: "Raccroché",
};

function messageErreur(e: unknown): string {
  const err = e as { code?: number; name?: string } | null;
  if (err?.code === 31401 || err?.code === 31208 || err?.name === "NotAllowedError") {
    return "Le micro est bloqué : autorisez-le pour ce site dans le navigateur, puis rappelez.";
  }
  return "L'appel n'a pas pu aboutir. Réessayez dans un instant.";
}

/** Bandeau de démo : la ligne de débordement, et un appel possible depuis le navigateur (jury, présentateur). */
export default function DemoBanner() {
  const [config, setConfig] = useState<VoiceConfig | null>(null);
  const [etat, setEtat] = useState<Etat>("repos");
  const [erreur, setErreur] = useState<string | null>(null);
  const device = useRef<Device | null>(null);
  const call = useRef<Call | null>(null);

  useEffect(() => {
    get<VoiceConfig>("/api/voice/config").then(setConfig, () => setConfig(null));
    return () => {
      call.current?.disconnect();
      device.current?.destroy();
    };
  }, []);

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
      c.on("accept", () => setEtat("en_ligne"));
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

  return (
    <section className="ag-demo" aria-label="Mode démo">
      <div>
        <strong>Mode démo</strong>
        {config.numero ? (
          <>
            {" · ligne "}
            <a href={`tel:${config.numero}`}>{config.numero}</a>
          </>
        ) : null}
        <p className="ag-muted">
          Appelez la ligne : l'IA décroche comme si tous les conseillers étaient occupés, puis la carte apparaît
          dans « Rappels ».
          {exemple ? ` Dites par exemple : « ${exemple.nom}, ${exemple.site} ».` : ""}
        </p>
        {erreur && <p className="ag-demo-erreur" role="alert">{erreur}</p>}
      </div>
      {config.navigateur && (
        <div className="ag-demo-actions">
          {etat !== "repos" && <span aria-live="polite">{ETAT_LABELS[etat]}</span>}
          {enCours ? (
            <button type="button" className="ag-btn" onClick={raccrocher}>
              Raccrocher
            </button>
          ) : (
            <button type="button" className="ag-btn ag-primaire" onClick={appeler}>
              Appeler depuis le navigateur
            </button>
          )}
        </div>
      )}
    </section>
  );
}
