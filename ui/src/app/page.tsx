"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

type ApiMessage = ChatMessage;
type ChatResponse = { conversation_id: string; answer: string };

export default function Home() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const savedId = window.localStorage.getItem("eos-conversation-id");
    if (!savedId) return;
    setConversationId(savedId);
    fetch(`/api/conversations/${savedId}/messages`)
      .then(async (response) => {
        if (response.status === 404) {
          window.localStorage.removeItem("eos-conversation-id");
          setConversationId(null);
          return [];
        }
        if (!response.ok) throw new Error("No se pudo cargar el historial.");
        return (await response.json()) as ApiMessage[];
      })
      .then((history) => setMessages(history))
      .catch((cause: unknown) => {
        setError(
          cause instanceof Error ? cause.message : "Error al cargar el historial.",
        );
      });
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const startNewConversation = useCallback(() => {
    window.localStorage.removeItem("eos-conversation-id");
    setConversationId(null);
    setMessages([]);
    setError(null);
  }, []);

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = input.trim();
    if (!message || loading) return;

    setInput("");
    setError(null);
    setLoading(true);
    setMessages((current) => [
      ...current,
      { id: crypto.randomUUID(), role: "user", content: message },
    ]);

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, conversation_id: conversationId }),
      });
      if (!response.ok) {
        const detail = (await response.json()) as { detail?: string };
        throw new Error(detail.detail ?? "EOS no pudo responder.");
      }

      const result = (await response.json()) as ChatResponse;
      setConversationId(result.conversation_id);
      window.localStorage.setItem("eos-conversation-id", result.conversation_id);
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: result.answer,
        },
      ]);
    } catch (cause: unknown) {
      setError(cause instanceof Error ? cause.message : "Error al contactar EOS.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-4xl flex-col px-4 py-8">
      <header className="mb-8 flex items-center justify-between border-b border-slate-800 pb-5">
        <div>
          <p className="text-sm font-semibold uppercase tracking-[0.25em] text-cyan-400">
            EOS SKINFACTORY
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-white">EOS Core</h1>
        </div>
        <div className="flex items-center gap-3">
          <Link className="text-sm text-slate-300 hover:text-white" href="/apps">
            Apps
          </Link>
          <Link className="text-sm text-slate-300 hover:text-white" href="/cluster">
            Clúster
          </Link>
          <Link className="text-sm text-slate-300 hover:text-white" href="/scaling">
            Escalado
          </Link>
          <button
            className="rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 transition hover:border-cyan-500 hover:text-white"
            onClick={startNewConversation}
            type="button"
          >
            Nueva conversación
          </button>
        </div>
      </header>

      <section
        aria-label="Conversación con EOS"
        aria-live="polite"
        className="flex-1 space-y-5 pb-6"
      >
        {messages.length === 0 && (
          <div className="mt-20 text-center">
            <h2 className="text-xl font-medium text-slate-200">
              ¿En qué puedo ayudarte?
            </h2>
            <p className="mt-2 text-sm text-slate-400">
              Tus conversaciones se guardan en la base de datos local.
            </p>
          </div>
        )}
        {messages.map((message) => (
          <article
            className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-3 ${
              message.role === "user"
                ? "ml-auto bg-cyan-950 text-cyan-50"
                : "mr-auto border border-slate-800 bg-slate-900 text-slate-100"
            }`}
            key={message.id}
          >
            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
              {message.role === "user" ? "Tú" : "EOS"}
            </p>
            <p>{message.content}</p>
          </article>
        ))}
        {loading && (
          <p className="text-sm text-slate-400" role="status">
            EOS está pensando…
          </p>
        )}
        {error && (
          <p className="rounded-lg border border-red-900 bg-red-950/50 p-3 text-sm text-red-200">
            {error}
          </p>
        )}
        <div ref={bottomRef} />
      </section>

      <form className="sticky bottom-0 bg-slate-950 py-3" onSubmit={sendMessage}>
        <label className="sr-only" htmlFor="prompt">
          Mensaje para EOS
        </label>
        <div className="flex gap-3">
          <textarea
            className="min-h-12 flex-1 resize-y rounded-xl border border-slate-700 bg-slate-900 px-4 py-3 text-white outline-none transition placeholder:text-slate-500 focus:border-cyan-500"
            id="prompt"
            maxLength={12000}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Escribe un mensaje…"
            rows={1}
            value={input}
          />
          <button
            className="self-end rounded-xl bg-cyan-600 px-5 py-3 font-medium text-white transition hover:bg-cyan-500 disabled:cursor-not-allowed disabled:opacity-50"
            disabled={loading || input.trim().length === 0}
            type="submit"
          >
            Enviar
          </button>
        </div>
        <p className="mt-2 text-center text-xs text-slate-500">
          Inferencia local con Ollama · Fase 1
        </p>
      </form>
    </main>
  );
}
