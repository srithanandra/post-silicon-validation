import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { chatTurn, getChatSession, startRun } from "../api";
import type { ChatMessage } from "../types";

const SESSION_KEY = "psv.chat.session";

function asArgs(args: Record<string, unknown> | undefined) {
  return {
    intent: typeof args?.intent === "string" ? args.intent : "run the active model",
    mock: args?.mock !== false,
    peripheral_id: typeof args?.peripheral_id === "string" ? args.peripheral_id : undefined,
  };
}

export default function ChatDock() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(() => localStorage.getItem(SESSION_KEY));
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!sessionId) return;
    getChatSession(sessionId)
      .then((s) => setMessages(s.messages ?? []))
      .catch(() => {
        localStorage.removeItem(SESSION_KEY);
        setSessionId(null);
      });
  }, [sessionId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, open]);

  const send = async () => {
    const text = draft.trim();
    if (!text || busy) return;
    setBusy(true);
    setError(null);
    setDraft("");
    try {
      const turn = await chatTurn(text, sessionId);
      setSessionId(turn.session_id);
      localStorage.setItem(SESSION_KEY, turn.session_id);
      setMessages(turn.messages);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Chat failed");
    } finally {
      setBusy(false);
    }
  };

  const confirm = async (msg: ChatMessage) => {
    setStarting(true);
    setError(null);
    try {
      const started = await startRun(asArgs(msg.args));
      navigate(`/agents?run=${started.run_id}`);
      setOpen(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start run");
    } finally {
      setStarting(false);
    }
  };

  const last = [...messages].reverse().find((m) => m.role === "assistant");

  return (
    <div className={`chat-dock${open ? " open" : ""}`}>
      {open ? (
        <div className="chat-panel">
          <div className="chat-panel-header">
            <div>
              <strong>Chat Agent</strong>
              <div className="chat-panel-sub">Asks questions or proposes a run — never mutates on its own</div>
            </div>
            <button type="button" className="icon-btn" onClick={() => setOpen(false)} title="Close chat">
              ✕
            </button>
          </div>
          <div className="chat-messages">
            {messages.length === 0 && (
              <p className="chat-empty">
                Ask about a register, or say “please run validation” / “write tests for flash” / “fix failing checks”.
              </p>
            )}
            {messages.map((m, i) => (
              <div key={`${m.ts ?? i}-${i}`} className={`chat-bubble ${m.role}`}>
                <div className="chat-bubble-text">{m.content}</div>
                {m.role === "assistant" && m.needs_confirmation && (
                  <button
                    type="button"
                    className="btn-primary"
                    disabled={starting || last !== m}
                    onClick={() => confirm(m)}
                  >
                    {starting ? "Starting…" : `Confirm ${m.intent ?? "run"}`}
                  </button>
                )}
              </div>
            ))}
            <div ref={bottomRef} />
          </div>
          {error && <div className="error-banner chat-error">{error}</div>}
          <form
            className="chat-input-row"
            onSubmit={(e) => {
              e.preventDefault();
              void send();
            }}
          >
            <input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="Ask or request a run…"
              disabled={busy}
            />
            <button type="submit" className="btn-primary" disabled={busy || !draft.trim()}>
              {busy ? "…" : "Send"}
            </button>
          </form>
        </div>
      ) : (
        <button type="button" className="chat-fab" onClick={() => setOpen(true)}>
          💬 Chat
        </button>
      )}
    </div>
  );
}
