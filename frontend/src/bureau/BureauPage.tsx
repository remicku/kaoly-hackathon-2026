import { useCallback, useEffect, useState } from "react";
import { get, post } from "../api";
import CockpitPage from "../cockpit/CockpitPage";
import type { Rappel } from "../types";
import DemoBanner from "./DemoBanner";
import Mails from "./Mails";
import Rappels from "./Rappels";
import "./bureau.css";

type Onglet = "rappels" | "mails" | "cockpit";
const ONGLETS: { id: Onglet; titre: string }[] = [
  { id: "rappels", titre: "Rappels" },
  { id: "mails", titre: "Mails" },
  { id: "cockpit", titre: "Cockpit" },
];

export default function BureauPage() {
  const [onglet, setOnglet] = useState<Onglet>("rappels");
  const [rappels, setRappels] = useState<Rappel[] | null>(null);
  const [erreur, setErreur] = useState(false);

  const charger = useCallback(() => {
    get<Rappel[]>("/api/rappels")
      .then((r) => {
        setRappels(r);
        setErreur(false);
      })
      .catch(() => setErreur(true));
  }, []);

  useEffect(() => {
    charger();
    const t = window.setInterval(charger, 5000);
    return () => window.clearInterval(t);
  }, [charger]);

  const traiter = (id: string) => {
    post<Rappel>(`/api/rappels/${encodeURIComponent(id)}/traite`).then(charger, () => setErreur(true));
  };

  const aRappeler = rappels?.filter((r) => r.statut !== "traite").length ?? 0;

  return (
    <div className="ag-page">
      <DemoBanner />
      <header className="ag-entete">
        <h1>Bureau</h1>
        <p className="ag-muted">
          Les appels pris par l'IA quand la ligne est pleine, les mails clients avec leur réponse préparée, et le
          travail du matin. Données Brévane de Paris et de Lyon.
        </p>
      </header>

      <nav className="ag-onglets" aria-label="Files de travail">
        {ONGLETS.map((o) => (
          <button
            key={o.id}
            type="button"
            className={`ag-onglet${onglet === o.id ? " ag-onglet-actif" : ""}`}
            aria-pressed={onglet === o.id}
            onClick={() => setOnglet(o.id)}
          >
            {o.titre}
            {o.id === "rappels" && aRappeler > 0 ? ` (${aRappeler})` : ""}
          </button>
        ))}
      </nav>

      {onglet === "rappels" && <Rappels rappels={rappels} erreur={erreur} onTraite={traiter} />}
      {onglet === "mails" && <Mails />}
      {onglet === "cockpit" && <CockpitPage />}
    </div>
  );
}
