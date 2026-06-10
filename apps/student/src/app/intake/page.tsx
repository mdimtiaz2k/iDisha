"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, ArrowUp, Sparkles } from "lucide-react";
import Link from "next/link";
import api from "@/lib/api";
import { useAppStore } from "@/store/app-store";

type Sender = "agent" | "student";
interface Message { id: string; sender: Sender; text: string }

export default function IntakePage() {
  const router = useRouter();
  const { language, setLanguage } = useAppStore();
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [isThinking, setIsThinking] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [isComplete, setIsComplete] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);
  const initialized = useRef(false);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isThinking]);

  useEffect(() => {
    if (initialized.current) return;
    initialized.current = true;

    const token = localStorage.getItem("idisha_token");
    if (!token) { router.push("/login"); return; }

    (async () => {
      setIsThinking(true);
      try {
        // Try to resume an existing active session first
        try {
          const { data: active } = await api.get("/api/v1/intake/sessions/active");
          setSessionId(active.session_id);
          setIsComplete(active.is_complete);

          // Reconstruct chat history from stored conversation
          const restored: Message[] = [];
          for (const msg of (active.conversation_history ?? []) as Array<{ type: string; data: { content: unknown } }>) {
            const content = typeof msg.data?.content === "string"
              ? msg.data.content
              : Array.isArray(msg.data?.content)
                ? (msg.data.content as Array<{ text?: string } | string>)
                    .map((c) => (typeof c === "string" ? c : c.text ?? ""))
                    .join(" ")
                    .trim()
              : "";
            if (!content) continue;
            restored.push({
              id: `restored-${restored.length}`,
              sender: msg.type === "human" ? "student" : "agent",
              text: content,
            });
          }

          if (restored.length > 0) {
            setMessages(restored);
          } else if (active.agent_message) {
            setMessages([{ id: "greeting", sender: "agent", text: active.agent_message }]);
          }
          return;
        } catch {
          // No active session — fall through to create a new one
        }

        const { data } = await api.post("/api/v1/intake/sessions", { language: language.toLowerCase() });
        setSessionId(data.session_id);
        setMessages([{ id: "greeting", sender: "agent", text: data.agent_message }]);
      } catch (err: unknown) {
        const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
        const msg = Array.isArray(detail)
          ? detail.map((e: { msg?: string }) => e.msg ?? String(e)).join(". ")
          : typeof detail === "string" ? detail : "Failed to start session. Please try again.";
        setError(msg);
      } finally {
        setIsThinking(false);
      }
    })();
  }, [language, router]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || isThinking || !sessionId || isComplete) return;

    setMessages((m) => [...m, { id: `s-${Date.now()}`, sender: "student", text }]);
    setDraft("");
    setIsThinking(true);

    try {
      const { data } = await api.post(`/api/v1/intake/sessions/${sessionId}/message`, {
        message: text,
        language: language.toLowerCase(),
      });
      setMessages((m) => [
        ...m,
        { id: `a-${Date.now()}`, sender: "agent", text: data.agent_message },
      ]);
      if (data.is_complete) setIsComplete(true);
    } catch {
      setMessages((m) => [
        ...m,
        { id: `err-${Date.now()}`, sender: "agent", text: "Sorry, I had a connection issue. Please try again." },
      ]);
    } finally {
      setIsThinking(false);
    }
  };

  return (
    <main className="relative min-h-screen overflow-hidden px-4 py-6 sm:px-6">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_top_right,rgba(217,119,87,0.2),transparent_28rem)]" />
      <div className="mx-auto flex min-h-[calc(100vh-3rem)] max-w-5xl flex-col rounded-[2rem] border border-primary/10 bg-white/70 shadow-[0_30px_80px_rgba(90,52,28,0.08)] backdrop-blur">

        <header className="flex items-center justify-between border-b border-primary/10 px-5 py-4 sm:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary text-lg font-semibold text-white">दि</div>
            <div>
              <p className="font-display text-2xl text-text-primary">Disha</p>
              <p className="text-sm text-text-primary/60">Your guided intake conversation</p>
            </div>
          </div>

          <div className="inline-flex rounded-full border border-primary/15 bg-bg-warm p-1 text-sm font-medium">
            {(["EN", "HI"] as const).map((lang) => (
              <button
                key={lang}
                type="button"
                onClick={() => setLanguage(lang)}
                className={`rounded-full px-4 py-2 transition ${
                  language === lang ? "bg-primary text-white shadow-sm" : "text-text-primary/70 hover:text-text-primary"
                }`}
              >
                {lang === "EN" ? "EN" : "हिं"}
              </button>
            ))}
          </div>
        </header>

        <div className="flex flex-1 flex-col overflow-hidden">
          <div className="flex-1 space-y-5 overflow-y-auto px-5 py-6 sm:px-8">

            {error && (
              <div className="rounded-[1.5rem] border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-700">
                {error}
              </div>
            )}

            {messages.map((msg) => {
              const isAgent = msg.sender === "agent";
              return (
                <div key={msg.id} className={`flex ${isAgent ? "justify-start" : "justify-end"}`}>
                  <div className={`max-w-[85%] rounded-[1.75rem] px-5 py-4 text-sm leading-7 shadow-sm sm:max-w-[70%] ${
                    isAgent
                      ? "rounded-bl-md border border-primary/10 bg-[#fffaf5] text-text-primary"
                      : "rounded-br-md bg-primary text-white"
                  }`}>
                    {isAgent && (
                      <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-primary-dark/70">
                        <Sparkles className="h-3.5 w-3.5" /> Disha
                      </div>
                    )}
                    <p>{msg.text}</p>
                  </div>
                </div>
              );
            })}

            {isThinking && (
              <div className="flex justify-start">
                <div className="rounded-[1.75rem] rounded-bl-md border border-primary/10 bg-[#fffaf5] px-5 py-4 shadow-sm">
                  <div className="mb-2 text-xs font-semibold uppercase tracking-[0.2em] text-primary-dark/70">Disha is thinking</div>
                  <div className="flex items-center gap-2">
                    {["-0.3s", "-0.15s", "0s"].map((d) => (
                      <span key={d} className="h-2.5 w-2.5 animate-bounce rounded-full bg-primary" style={{ animationDelay: d }} />
                    ))}
                  </div>
                </div>
              </div>
            )}

            {isComplete && (
              <div className="flex justify-center">
                <div className="rounded-[1.75rem] border border-primary/20 bg-primary/5 px-6 py-6 text-center">
                  <p className="text-lg font-semibold text-primary-dark">Intake complete!</p>
                  <p className="mt-1 text-sm text-text-primary/70">
                    Your counselor will build your profile. Recommendations will appear in your profile.
                  </p>
                  <Link
                    href="/profile"
                    className="mt-4 inline-flex items-center gap-2 rounded-full bg-primary px-6 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-dark"
                  >
                    Go to my profile <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>
              </div>
            )}

            <div ref={endRef} />
          </div>

          <form
            onSubmit={handleSubmit}
            className="border-t border-primary/10 bg-white/80 px-5 py-4 sm:px-8"
          >
            <div className="flex items-end gap-3 rounded-[1.5rem] border border-primary/15 bg-bg-warm px-4 py-3 shadow-inner">
              <textarea
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }}
                rows={1}
                disabled={isComplete || !!error}
                placeholder={isComplete ? "Intake complete" : language === "HI" ? "अपना जवाब यहाँ लिखें…" : "Type your response here…"}
                className="max-h-40 min-h-[2.5rem] flex-1 resize-none bg-transparent text-sm text-text-primary outline-none placeholder:text-text-primary/45 disabled:opacity-50"
              />
              <button
                type="submit"
                disabled={!draft.trim() || isThinking || isComplete || !!error}
                className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-primary text-white transition hover:bg-primary-dark disabled:cursor-not-allowed disabled:bg-primary/40"
              >
                <ArrowUp className="h-4 w-4" />
              </button>
            </div>
          </form>
        </div>
      </div>
    </main>
  );
}
