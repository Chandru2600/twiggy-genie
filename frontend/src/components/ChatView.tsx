import { FormEvent, KeyboardEvent, ReactNode, useEffect, useRef, useState } from "react";
import { RotateCcw, Send, ShieldAlert, Sparkles, Wrench } from "lucide-react";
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

interface Props {
  profile: Profile;
  onCartChange: (cart: Cart) => void;
  onOrderUpdate: (order: Order) => void;
}

function renderFormattedText(text: string): ReactNode[] {
  // Lightweight safe renderer for **bold** and `code` without dangerouslySetInnerHTML.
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

const QUICK_PROMPTS = [
  "Order something spicy under 300 in 30 minutes, no peanuts",
  "Get me a light Jain lunch",
  "Order from Spice House 7, whatever they recommend",
  "Something nice",
  "Bhaiya ek veg thali bhejo 300 ke andar, moongphali nahi",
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
  const [streamingTraces, setStreamingTraces] = useState<ToolCallTrace[]>([]);
  const [streamingText, setStreamingText] = useState("");
  const [error, setError] = useState<string | null>(null);

  const endRef = useRef<HTMLDivElement | null>(null);
  const formRef = useRef<HTMLFormElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingText, streamingTraces]);

  async function sendText(raw: string) {
    const text = raw.trim();
    if (!text || busy) return;
    setError(null);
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
      if (done.order) onOrderUpdate(done.order);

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
            Calls the exact same 8 MCP tools at <code>/mcp</code> · Visible tool-call traces on every turn
          </p>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={handleReset} disabled={busy}>
          <RotateCcw size={14} aria-hidden="true" /> New Chat
        </button>
      </div>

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

      <div className="quick-prompts" aria-label="Sample prompts">
        {QUICK_PROMPTS.map((q) => (
          <button key={q} type="button" className="chip" onClick={() => sendText(q)} disabled={busy}>
            {q}
          </button>
        ))}
      </div>

      <form ref={formRef} className="chat-composer" onSubmit={handleSubmit}>
        <label htmlFor="chat-input" className="visually-hidden">
          Message Genie
        </label>
        <textarea
          id="chat-input"
          rows={1}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask Genie: 'spicy veg meal under 300, no peanuts, in 30 min'..."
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
