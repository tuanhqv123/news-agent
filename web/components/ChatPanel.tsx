"use client";

import * as React from "react";
import {
  ArrowUp,
  ChevronDown,
  Sparkles,
  Square,
  Trash2,
} from "lucide-react";
import { ChatSettings } from "./ChatSettings";
import { Favicon } from "./Favicon";
import { streamChat } from "@/lib/api";
import { cleanDomain, cn } from "@/lib/utils";
import type { ChatCitation, ChatMessage, LlmConfig } from "@/lib/types";

interface ChatPanelProps {
  slug: string;
  title?: string;
}

interface Turn {
  role: "user" | "assistant";
  content: string;
  citations?: ChatCitation[];
  streaming?: boolean;
}

/**
 * Sticky bottom chat — "talk to this article". A pill composer is pinned to the
 * bottom of the viewport; the conversation slides up in a panel above it and the
 * answers are grounded only in this story's sources.
 */
export function ChatPanel({ slug, title }: ChatPanelProps) {
  const [turns, setTurns] = React.useState<Turn[]>([]);
  const [input, setInput] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [open, setOpen] = React.useState(true);
  const [llm, setLlm] = React.useState<LlmConfig>({});
  const abortRef = React.useRef<AbortController | null>(null);
  const scrollRef = React.useRef<HTMLDivElement>(null);
  const taRef = React.useRef<HTMLTextAreaElement>(null);

  React.useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [turns, open]);

  function autosize() {
    const ta = taRef.current;
    if (!ta) return;
    ta.style.height = "0px";
    ta.style.height = Math.min(ta.scrollHeight, 160) + "px";
  }

  async function send(text: string) {
    const message = text.trim();
    if (!message || busy) return;

    const history: ChatMessage[] = turns.map((t) => ({
      role: t.role,
      content: t.content,
    }));

    setInput("");
    requestAnimationFrame(autosize);
    setOpen(true);
    setTurns((prev) => [
      ...prev,
      { role: "user", content: message },
      { role: "assistant", content: "", streaming: true },
    ]);
    setBusy(true);

    const ctrl = new AbortController();
    abortRef.current = ctrl;

    const llmConfig: LlmConfig | undefined =
      llm.base_url || llm.api_key || llm.model ? llm : undefined;

    try {
      const stream = streamChat(
        slug,
        { message, history, llm: llmConfig },
        ctrl.signal
      );
      for await (const ev of stream) {
        if ("delta" in ev) {
          setTurns((prev) =>
            updateLast(prev, (t) => ({ ...t, content: t.content + ev.delta }))
          );
        } else if ("done" in ev) {
          setTurns((prev) =>
            updateLast(prev, (t) => ({
              ...t,
              streaming: false,
              citations: ev.citations,
            }))
          );
        }
      }
    } catch {
      setTurns((prev) =>
        updateLast(prev, (t) => ({
          ...t,
          streaming: false,
          content: t.content || "Sorry — I couldn't reach the answer service.",
        }))
      );
    } finally {
      setTurns((prev) => updateLast(prev, (t) => ({ ...t, streaming: false })));
      setBusy(false);
      abortRef.current = null;
    }
  }

  function stop() {
    abortRef.current?.abort();
    setBusy(false);
  }

  function clear() {
    stop();
    setTurns([]);
  }

  const hasTurns = turns.length > 0;

  return (
    <div className="fixed inset-x-0 bottom-0 z-50">
      {/* fade so article text dissolves under the bar */}
      <div className="pointer-events-none h-16 bg-gradient-to-t from-bg to-transparent" />

      <div className="bg-bg/40 backdrop-blur-[2px]">
        <div className="pointer-events-none mx-auto max-w-[820px] px-4 pb-4 sm:px-6">
          {/* Conversation panel */}
          {hasTurns && open && (
            <div className="pointer-events-auto mb-2.5 animate-fade-up overflow-hidden rounded-[1.75rem] border border-border bg-card/95 shadow-card backdrop-blur-xl">
              <div className="flex items-center gap-2 border-b border-border/70 px-4 py-2.5">
                <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-accent/15 ring-1 ring-accent/30">
                  <Sparkles className="h-3 w-3 text-accent" />
                </span>
                <p className="min-w-0 flex-1 truncate text-xs text-muted">
                  Chatting about{" "}
                  <span className="font-medium text-fg">
                    {title || "this story"}
                  </span>
                </p>
                <button
                  onClick={clear}
                  className="rounded-md p-1 text-muted transition-colors hover:text-fg"
                  aria-label="Clear conversation"
                  title="Clear"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() => setOpen(false)}
                  className="rounded-md p-1 text-muted transition-colors hover:text-fg"
                  aria-label="Collapse"
                  title="Collapse"
                >
                  <ChevronDown className="h-4 w-4" />
                </button>
              </div>
              <div
                ref={scrollRef}
                className="max-h-[52vh] space-y-5 overflow-y-auto px-4 py-4"
              >
                {turns.map((t, i) => (
                  <ChatTurn key={i} turn={t} />
                ))}
              </div>
            </div>
          )}

          {/* Sticky composer pill */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send(input);
            }}
            className="pointer-events-auto flex items-end gap-2 rounded-[1.6rem] border border-border bg-card/90 p-2 pl-4 shadow-card backdrop-blur-xl transition-colors focus-within:border-accent/50"
          >
            <textarea
              ref={taRef}
              value={input}
              onChange={(e) => {
                setInput(e.target.value);
                autosize();
              }}
              onFocus={() => {
                if (hasTurns) setOpen(true);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send(input);
                }
              }}
              rows={1}
              placeholder="Ask anything about this story…"
              className="max-h-40 flex-1 resize-none self-center bg-transparent py-1.5 text-[0.95rem] text-fg outline-none placeholder:text-muted"
            />
            {hasTurns && !open && (
              <button
                type="button"
                onClick={() => setOpen(true)}
                className="mb-0.5 flex h-9 items-center gap-1 rounded-full border border-border px-3 text-xs text-muted transition-colors hover:text-fg"
              >
                {turns.filter((t) => t.role === "user").length} Q
              </button>
            )}
            <div className="mb-0.5">
              <ChatSettings config={llm} onChange={setLlm} />
            </div>
            {busy ? (
              <button
                type="button"
                onClick={stop}
                className="mb-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-hover text-fg transition-colors hover:bg-border"
                aria-label="Stop"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="mb-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-accent text-bg transition-all hover:bg-accent/90 disabled:opacity-40"
                aria-label="Send"
              >
                <ArrowUp className="h-4 w-4" />
              </button>
            )}
          </form>
        </div>
      </div>
    </div>
  );
}

function updateLast(turns: Turn[], fn: (t: Turn) => Turn): Turn[] {
  if (turns.length === 0) return turns;
  const copy = [...turns];
  copy[copy.length - 1] = fn(copy[copy.length - 1]);
  return copy;
}

function ChatTurn({ turn }: { turn: Turn }) {
  if (turn.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-accent/15 px-4 py-2.5 text-sm text-fg">
          {turn.content}
        </div>
      </div>
    );
  }
  return (
    <div className="flex gap-3">
      <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent/15 ring-1 ring-accent/30">
        <Sparkles className="h-3.5 w-3.5 text-accent" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="prose-news text-[0.95rem] leading-relaxed">
          <AssistantText content={turn.content} streaming={turn.streaming} />
        </div>
        {turn.citations && turn.citations.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {turn.citations.map((c) => (
              <a
                key={c.marker}
                href={c.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-full border border-border bg-bg/50 px-2.5 py-1 text-[0.7rem] font-medium text-muted transition-colors hover:border-accent/40 hover:text-fg"
              >
                <span className="flex h-4 min-w-4 items-center justify-center rounded bg-accent/15 px-1 text-[0.6rem] font-semibold text-accent">
                  {c.marker}
                </span>
                <Favicon domain={c.domain} size={14} />
                {cleanDomain(c.domain)}
              </a>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/** Render assistant text, turning [n] into small inline chips, with a caret while streaming. */
function AssistantText({
  content,
  streaming,
}: {
  content: string;
  streaming?: boolean;
}) {
  const parts = content.split(/(\[\d+\])/g);
  return (
    <p className="m-0">
      {parts.map((p, i) => {
        const m = p.match(/^\[(\d+)\]$/);
        if (m) {
          return (
            <span
              key={i}
              className="mx-0.5 inline-flex h-[1.15em] min-w-[1.15em] -translate-y-[0.1em] items-center justify-center rounded-[0.35em] bg-accent/15 px-[0.3em] align-baseline text-[0.7em] font-semibold text-accent"
            >
              {m[1]}
            </span>
          );
        }
        return <span key={i}>{p}</span>;
      })}
      {streaming && (
        <span
          className={cn(
            "ml-0.5 inline-block h-[1.05em] w-[2px] -translate-y-[0.1em] animate-blink bg-accent align-middle"
          )}
        />
      )}
    </p>
  );
}
