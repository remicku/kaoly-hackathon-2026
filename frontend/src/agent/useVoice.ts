import { useCallback, useEffect, useRef, useState } from "react";

// API Web Speech (Chrome, Edge, Safari). Absente de Firefox : `disponible` vaut alors false
// et l'interface masque le bouton micro.
type RecognitionResult = { results: ArrayLike<ArrayLike<{ transcript: string }>> };
type Recognition = {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((e: RecognitionResult) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

function recognitionCtor(): (new () => Recognition) | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null) as (new () => Recognition) | null;
}

export function useVoice(onResult: (texte: string) => void) {
  const [ecoute, setEcoute] = useState(false);
  const recRef = useRef<Recognition | null>(null);
  const cbRef = useRef(onResult);
  const disponible = recognitionCtor() !== null;
  const synthese = typeof window !== "undefined" && "speechSynthesis" in window;

  useEffect(() => {
    cbRef.current = onResult;
  }, [onResult]);

  useEffect(() => () => recRef.current?.abort(), []);

  const demarrer = useCallback(() => {
    const Ctor = recognitionCtor();
    if (!Ctor || recRef.current) return;
    const rec = new Ctor();
    rec.lang = "fr-FR";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (e) => {
      const texte = e.results[0]?.[0]?.transcript?.trim();
      if (texte) cbRef.current(texte);
    };
    const fin = () => {
      recRef.current = null;
      setEcoute(false);
    };
    rec.onend = fin;
    rec.onerror = fin;
    recRef.current = rec;
    setEcoute(true);
    rec.start();
  }, []);

  const arreter = useCallback(() => {
    recRef.current?.stop();
  }, []);

  const parler = useCallback(
    (texte: string) => {
      if (!synthese) return;
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(texte);
      u.lang = "fr-FR";
      const voixFr = window.speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith("fr"));
      if (voixFr) u.voice = voixFr;
      window.speechSynthesis.speak(u);
    },
    [synthese],
  );

  return { disponible, ecoute, demarrer, arreter, parler };
}
