import { useEffect, useState } from "react";
import { get } from "../api";

type Correspondance = { numero: string; client_id: string; client_nom: string; site: "Paris" | "Lyon" };
type DemoWhatsapp = { numero_whatsapp: string | null; correspondances: Correspondance[] };

// Table de démo du canal WhatsApp : affichée seulement si le sandbox Twilio est configuré côté serveur.
export default function WhatsappDemo() {
  const [demo, setDemo] = useState<DemoWhatsapp | null>(null);

  useEffect(() => {
    get<DemoWhatsapp>("/api/demo/whatsapp")
      .then(setDemo)
      .catch(() => setDemo(null));
  }, []);

  if (!demo || !demo.numero_whatsapp || demo.correspondances.length === 0) return null;

  return (
    <section className="ag-whatsapp" aria-label="Démo WhatsApp">
      <h2>Aussi sur WhatsApp</h2>
      <p className="ag-muted">
        Le même agent répond au {demo.numero_whatsapp}. Pour la démo, chaque téléphone de l'équipe joue un vrai client du
        jeu de données :
      </p>
      <ul className="ag-wa-liste">
        {demo.correspondances.map((c) => (
          <li key={c.numero + c.client_id}>
            <span className="ag-wa-numero">{c.numero}</span> → {c.client_nom} <span className="ag-badge">{c.site}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
