import { useEffect, useRef, useState } from "react";
import type { Call, Device } from "@twilio/voice-sdk";
import type Vapi from "@vapi-ai/web";
import { get } from "../api";
import "./telephone.css";

interface VoiceConfig {
  number: string | null;
  browser: boolean;
  vapi: { public_key: string; assistant_id: string } | null; // browser call through Vapi, otherwise Twilio
  sample_clients: { name: string; site: string }[];
}

type CallState = "idle" | "connecting" | "live" | "ended";

function errorMessage(e: unknown): string {
  const err = e as { code?: number; name?: string } | null;
  if (err?.code === 31401 || err?.code === 31208 || err?.name === "NotAllowedError") {
    return "Microphone blocked: allow it for this site, then call again.";
  }
  return "The call did not go through. Try again in a moment.";
}

const formatCallTime = (s: number) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

function HandsetIcon() {
  return (
    <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true">
      <path
        fill="currentColor"
        d="M6.6 10.8a15.1 15.1 0 0 0 6.6 6.6l2.2-2.2c.3-.3.7-.4 1-.2 1.1.4 2.3.6 3.6.6.6 0 1 .4 1 1V20c0 .6-.4 1-1 1A17 17 0 0 1 3 4c0-.6.4-1 1-1h3.5c.6 0 1 .4 1 1 0 1.3.2 2.5.6 3.6.1.3 0 .7-.2 1z"
      />
    </svg>
  );
}

/** Floating phone: the overflow line, callable from the browser. */
export default function Telephone() {
  const [config, setConfig] = useState<VoiceConfig | null>(null);
  const [open, setOpen] = useState(false);
  const [state, setState] = useState<CallState>("idle");
  const [error, setError] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [time, setTime] = useState(() => new Date());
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
    const t = window.setInterval(() => setTime(new Date()), 15000);
    return () => window.clearInterval(t);
  }, []);

  useEffect(() => {
    if (state !== "live") return;
    const t = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(t);
  }, [state]);

  if (!config || (!config.number && !config.browser)) return null;

  const endCall = () => {
    call.current = null;
    vapi.current = null;
    device.current?.destroy();
    device.current = null;
    setState("ended");
  };

  const startCall = async () => {
    setError(null);
    setState("connecting");
    try {
      if (config.vapi) {
        // The SDK is published as CommonJS: once built, the import returns { default: { default: Vapi } }.
        const mod = await import("@vapi-ai/web");
        const exp = mod.default as unknown as typeof Vapi | { default: typeof Vapi };
        const VapiClient = "default" in exp ? exp.default : exp;
        const v = new VapiClient(config.vapi.public_key);
        vapi.current = v;
        v.on("call-start", () => {
          setSeconds(0);
          setState("live");
        });
        v.on("call-end", endCall);
        v.on("error", (e: unknown) => {
          console.error("[telephone] Vapi error", e);
          setError(errorMessage(e));
          v.stop();
          endCall();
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
        setError(errorMessage(e));
        endCall();
      });
      const c = await d.connect();
      call.current = c;
      c.on("accept", () => {
        setSeconds(0);
        setState("live");
      });
      c.on("disconnect", endCall);
      c.on("cancel", endCall);
      c.on("reject", endCall);
      c.on("error", (e: unknown) => setError(errorMessage(e)));
    } catch (e) {
      console.error("[telephone] call failed", e);
      setError(errorMessage(e));
      endCall();
    }
  };

  const hangUp = () => {
    call.current?.disconnect();
    vapi.current?.stop();
    endCall();
  };

  const inCall = state === "connecting" || state === "live";
  const example = config.sample_clients[0];
  const subtitle =
    state === "connecting"
      ? "Calling…"
      : state === "live"
        ? formatCallTime(seconds)
        : state === "ended"
          ? "Call ended"
          : "Overflow line";

  return (
    <div className="tel-zone">
      {open && (
        <section className="tel" aria-label="Phone">
          <div className="tel-screen">
            <div className="tel-bar" aria-hidden="true">
              <span>{time.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}</span>
              <span className="tel-notch" />
              <span className="tel-signal">
                <i />
                <i />
                <i />
                <i />
              </span>
            </div>

            <div className={`tel-contact${state === "live" ? " tel-contact-live" : ""}`}>
              <div className="tel-avatar" aria-hidden="true">
                B
              </div>
              <p className="tel-name">Brévane front desk</p>
              <p className="tel-sub" aria-live="polite">
                {subtitle}
              </p>
              {config.number && (
                <a className="tel-number" href={`tel:${config.number}`}>
                  {config.number}
                </a>
              )}
            </div>

            <div className="tel-info">
              {error ? (
                <p className="tel-error" role="alert">
                  {error}
                </p>
              ) : example && !inCall ? (
                <p>
                  Introduce yourself, for example: "{example.name}, {example.site}". The call then shows up in Call-backs.
                </p>
              ) : inCall ? (
                <p>Speak normally, the assistant is listening.</p>
              ) : null}
            </div>

            <div className="tel-controls">
              {config.browser ? (
                inCall ? (
                  <button type="button" className="tel-round tel-hang-up" onClick={hangUp}>
                    <HandsetIcon />
                    <span className="tel-caption">Hang up</span>
                  </button>
                ) : (
                  <button type="button" className="tel-round tel-call" onClick={startCall}>
                    <HandsetIcon />
                    <span className="tel-caption">Call</span>
                  </button>
                )
              ) : (
                <p className="tel-sub">Call the number above.</p>
              )}
            </div>
            <span className="tel-home" aria-hidden="true" />
          </div>
        </section>
      )}

      <button
        type="button"
        className={`tel-launcher${inCall ? " tel-launcher-live" : ""}`}
        aria-expanded={open}
        aria-label={open ? "Close the phone" : "Open the phone"}
        onClick={() => setOpen((o) => !o)}
      >
        {open ? <span className="tel-close" aria-hidden="true">×</span> : <HandsetIcon />}
      </button>
    </div>
  );
}
