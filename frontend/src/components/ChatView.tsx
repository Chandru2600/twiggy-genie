import { FormEvent, KeyboardEvent, ReactNode, useEffect, useRef, useState } from "react";
import { History, Mic, MicOff, RotateCcw, Send, ShieldAlert, Sparkles, Wrench } from "lucide-react";
import { api, ApiError, Cart, Order, Profile, ToolCallTrace } from "../api";
import { OrderCard } from "./OrderCard";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  toolCalls?: ToolCallTrace[];
  mode?: string;
  latencyMs?: number;
  guardrailBlocked?: boolean;
  needsConfirmation?: boolean;
  order?: Order | null;
}

interface UsualSummary {
  has_usual: boolean;
  order_id?: string;
  restaurant_name?: string;
  items?: Array<{ dish_id: string; name: string; quantity: number; unit_price: number; line_total: number }>;
  estimated_subtotal?: number;
  safe_to_reorder?: boolean;
  blocked_reasons?: string[];
  favourite_cuisine?: string | null;
  favourite_dish?: string | null;
}

interface Props {
  profile: Profile;
  onCartChange: (cart: Cart) => void;
  onOrderUpdate: (order: Order) => void;
}

// Browser Web Speech API minimal typing (absent from default DOM lib in some TS versions)
interface SpeechRecEvent {
  results: { 0: { 0: { transcript: string } } };
}
interface SpeechRecInstance {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((e: SpeechRecEvent) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}
type SpeechRecCtor = new () => SpeechRecInstance;

function renderFormattedText(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={idx} style={{ background: "rgb(28 25 23 / 0.08)", padding: "0.08rem 0.3rem", borderRadius: "4px", fontSize: "0.86em" }}>
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

const SESSION_ID = "web-main";

const DEMO_CHIPS = [
  "Spicy veg meal under Rs 300, no peanuts, 30 minutes",
  "Jain thali in Mumbai under Rs 500",
  "Order from R007, whatever they recommend",
  "Dinner for 4 under Rs 1,200",
  "Order my usual",
];

export function ChatView({ profile, onCartChange, onOrderUpdate }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content: `Hi ${profile.name.split(" ")[0]}! I'm **Genie**. Your active guardrails are **${profile.diet}** diet${
        profile.allergens.length ? ` · blocking **${profile.allergens.join(", ")}**` : ""
      }${profile.city ? ` · delivering in **${profile.city}**` : ""}.\nTell me what you'd like to eat—I'll always show a preview and wait for your explicit **yes** before placing any order.`,
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [voiceNote, setVoiceNote] = useState<string | null>(null);
  const [usual, setUsual] = useState<UsualSummary | null>(null);
  const [streamingTraces, setStreamingTraces] = useState<ToolCallTrace[]>([]);
  const [streamingText, setStreamingText] = useState("");
  const [error, setError] = useState<string | null>(null);

  const endRef = useRef<HTMLDivElement | null>(null);
  const formRef = useRef<HTMLFormElement | null>(null);
  const recRef = useRef<SpeechRecInstance | null>(null);

  useEffect(() => {
    api
      .getUsual()
      .then((res) => setUsual(res))
      .catch(() => {});
  }, [profile]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingText, streamingTraces]);

  // Live order updates inside chat (D4): poll active inline orders until DELIVERED or CANCELLED.
  const activeOrderIds = messages
    .map((m) => m.order)
    .filter((o): o is Order => Boolean(o && o.status !== "DELIVERED" && o.status !== "CANCELLED"))
    .map((o) => o.id);
  const activeOrderKey = Array.from(new Set(activeOrderIds)).join(",");

  useEffect(() => {
    if (!activeOrderKey) return;
    const ids = activeOrderKey.split(",");
    const timer = window.setInterval(() => {
      ids.forEach((oid) => {
        api
          .getOrder(oid)
          .then((fresh) => {
            onOrderUpdate(fresh);
            setMessages((prev) =>
              prev.map((m) => (m.order && m.order.id === fresh.id ? { ...m, order: fresh } : m))
            );
          })
          .catch(() => {});
      });
    }, 5000);
    return () => window.clearInterval(timer);
  }, [activeOrderKey, onOrderUpdate]);

  async function sendText(raw: string) {
    const text = raw.trim();
    if (!text || busy) return;
    setError(null);
    setVoiceNote(null);
    setInput("");
    setBusy(true);
    setStreamingTraces([]);
    setStreamingText("");

    const userMsg: ChatMessage = { id: `u-${Date.now()}`, role: "user", content: text };
    const historyPayload = messages
      .filter((m) => m.id !== "welcome")
      .slice(-8)
      .map((m) => ({ role: m.role, content: m.content }));
    setMessages((prev) => [...prev, userMsg]);

    try {
      const done = await api.streamChat(
        text,
        SESSION_ID,
        historyPayload,
        (tc) => setStreamingTraces((prev) => [...prev, tc]),
        (chunk) => setStreamingText((prev) => prev + chunk)
      );

      onCartChange(done.cart);
      if (done.order) {
        onOrderUpdate(done.order);
        api
          .getUsual()
          .then((res) => setUsual(res))
          .catch(() => {});
      }

      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: done.reply,
          toolCalls: done.tool_calls,
          mode: done.mode,
          latencyMs: done.latency_ms,
          guardrailBlocked: done.guardrail_blocked,
          needsConfirmation: done.needs_confirmation,
          order: done.order,
        },
      ]);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to reach Genie.");
    } finally {
      setStreamingText("");
      setStreamingTraces([]);
      setBusy(false);
    }
  }

  function handleVoiceToggle() {
    setVoiceNote(null);
    if (listening) {
      recRef.current?.stop();
      setListening(false);
      return;
    }
    const w = window as unknown as { SpeechRecognition?: SpeechRecCtor; webkitSpeechRecognition?: SpeechRecCtor };
    const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Ctor) {
      setVoiceNote("Voice ordering requires Chrome desktop/Android (Web Speech API). Please type your order below.");
      return;
    }
    const rec = new Ctor();
    rec.lang = "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (ev) => {
      const transcript = ev.results?.[0]?.[0]?.transcript || "";
      if (transcript.trim()) {
        setInput(transcript);
        sendText(transcript);
      }
    };
    rec.onerror = () => {
      setVoiceNote("Could not capture audio. Check microphone permissions or type your order.");
      setListening(false);
    };
    rec.onend = () => setListening(false);
    recRef.current = rec;
    setListening(true);
    rec.start();
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    sendText(input);
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // IME-safe Enter-to-submit: never submit while composing CJK/Indic IME candidates.
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (e.nativeEvent.isComposing || e.keyCode === 229) return;
      formRef.current?.requestSubmit();
    }
  }

  async function handleReset() {
    await api.resetChat(SESSION_ID).catch(() => {});
    setMessages((prev) => prev.slice(0, 1));
    setError(null);
    setVoiceNote(null);
  }

  return (
    <section className="chat-layout" aria-label="Genie AI chat">
      <div className="chat-topbar">
        <div>
          <h1 style={{ fontSize: "1.45rem", display: "flex", alignItems: "center", gap: "0.45rem" }}>
            <Sparkles size={20} color="#c2410c" aria-hidden="true" />
            Genie Chat
          </h1>
          <p className="muted" style={{ fontSize: "0.82rem" }}>
            Calls the exact same 8 MCP tools at <code>/mcp</code> · Visible traces, voice &amp; live tracking
          </p>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={handleReset} disabled={busy}>
          <RotateCcw size={14} aria-hidden="true" /> New Chat
        </button>
      </div>

      {usual?.has_usual && (
        <div
          className="card row-between"
          style={{ padding: "0.65rem 0.9rem", background: "var(--surface-muted)" }}
          aria-label="Your usual order"
        >
          <div className="row-gap" style={{ minInlineSize: 0 }}>
            <History size={16} color="#c2410c" aria-hidden="true" />
            <div style={{ fontSize: "0.84rem" }}>
              <strong>Your usual:</strong>{" "}
              {usual.items?.map((it) => `${it.quantity}x ${it.name}`).join(", ")} from{" "}
              <strong>{usual.restaurant_name}</strong>
              {usual.favourite_cuisine ? ` · Fav: ${usual.favourite_cuisine}` : ""}
            </div>
            <span className={`badge ${usual.safe_to_reorder ? "badge-veg" : "badge-danger"}`}>
              {usual.safe_to_reorder ? "Safe now" : "Blocked by profile"}
            </span>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => sendText("Order my usual")}
            disabled={busy}
          >
            Reorder
          </button>
        </div>
      )}

      <div className="chat-messages" aria-live="polite">
        {messages.map((m) => (
          <div key={m.id} className={`msg-row ${m.role} ${m.guardrailBlocked ? "blocked" : ""}`}>
            <div className="msg-bubble">
              {m.guardrailBlocked && (
                <div className="row-gap" style={{ marginBottom: "0.3rem", fontWeight: 700, fontSize: "0.82rem" }}>
                  <ShieldAlert size={14} aria-hidden="true" /> Guardrail protection triggered
                </div>
              )}
              {renderFormattedText(m.content)}
            </div>

            {m.order && (
              <div style={{ inlineSize: "100%" }}>
                <OrderCard order={m.order} />
              </div>
            )}

            {m.needsConfirmation && (
              <div className="row-gap">
                <button type="button" className="btn btn-primary btn-sm" onClick={() => sendText("yes")} disabled={busy}>
                  Yes, place order
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => sendText("make it cheaper")} disabled={busy}>
                  Make it cheaper
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => sendText("make it spicier")} disabled={busy}>
                  Make it spicier
                </button>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => sendText("no")} disabled={busy}>
                  No, edit cart
                </button>
              </div>
            )}

            {m.toolCalls && m.toolCalls.length > 0 && (
              <details className="trace-panel">
                <summary>
                  <Wrench size={13} aria-hidden="true" />
                  <span>
                    {m.toolCalls.length} MCP tool call{m.toolCalls.length > 1 ? "s" : ""} · {m.mode} · {m.latencyMs?.toFixed(0)}ms
                  </span>
                </summary>
                <div className="trace-list">
                  {m.toolCalls.map((tc, i) => (
                    <div key={i} className={`trace-item ${tc.is_error ? "error" : ""}`}>
                      <div className="row-between">
                        <strong>{tc.tool}</strong>
                        <span className="muted tabular">{tc.latency_ms.toFixed(1)}ms</span>
                      </div>
                      <div>In: {JSON.stringify(tc.input)}</div>
                      <div>Out: {tc.summary}</div>
                    </div>
                  ))}
                </div>
              </details>
            )}
          </div>
        ))}

        {busy && (
          <div className="msg-row assistant">
            <div className="msg-bubble">
              {streamingText ? renderFormattedText(streamingText) : "Genie is checking safe restaurants and guardrails..."}
            </div>
            {streamingTraces.length > 0 && (
              <div className="trace-panel">
                <div className="row-gap muted">
                  <Wrench size={12} aria-hidden="true" /> Running: {streamingTraces.map((t) => t.tool).join(" → ")}
                </div>
              </div>
            )}
          </div>
        )}
        <div ref={endRef} />
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          <span>{error}</span>
        </div>
      )}

      {voiceNote && (
        <div className="alert alert-warn" role="status">
          <span>{voiceNote}</span>
        </div>
      )}

      <div className="quick-prompts" aria-label="Evaluator demo prompts">
        {DEMO_CHIPS.map((q) => (
          <button key={q} type="button" className="chip" onClick={() => sendText(q)} disabled={busy}>
            {q}
          </button>
        ))}
      </div>

      <form
        ref={formRef}
        className="chat-composer"
        style={{ gridTemplateColumns: "auto minmax(0, 1fr) auto" }}
        onSubmit={handleSubmit}
      >
        <button
          type="button"
          className={`btn ${listening ? "btn-danger" : "btn-ghost"} btn-sm`}
          onClick={handleVoiceToggle}
          disabled={busy}
          aria-label={listening ? "Stop voice input" : "Start voice input"}
          title={listening ? "Stop listening" : "Voice order (Web Speech API)"}
        >
          {listening ? <MicOff size={16} aria-hidden="true" /> : <Mic size={16} aria-hidden="true" />}
        </button>
        <label htmlFor="chat-input" className="visually-hidden">
          Message Genie
        </label>
        <textarea
          id="chat-input"
          rows={1}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask Genie or tap the mic: 'spicy veg meal under 300, no peanuts, 30 min'..."
          disabled={busy}
        />
        <button type="submit" className="btn btn-primary" disabled={busy || !input.trim()} aria-label="Send message">
          <Send size={16} aria-hidden="true" />
          <span>Send</span>
        </button>
      </form>
    </section>
  );
}
