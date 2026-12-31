import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  GraduationCap,
  RotateCcw,
  Sparkles,
  Square,
} from "lucide-react";
import type { ChatMessage } from "../types";
import MessageBubble from "./MessageBubble";

interface ChatWindowProps {
  messages: ChatMessage[];
  isStreaming: boolean;
  loading: boolean;
  loadError: string | null;
  hasReadyFiles: boolean;
  onReload: () => void;
  onSend: (text: string) => void;
  onRetry: (message: ChatMessage) => void;
  onStop: () => void;
}

// Shown on the empty chat screen; clicking one sends it as a question
const SUGGESTIONS = [
  "Explain database normalization with a simple example",
  "What is an operating system? Explain its main functions",
  "Help me understand Big-O notation",
  "Give me a 3-step plan to revise for an exam",
];

const MAX_MESSAGE_CHARS = 4000;

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// The chat area: messages list + message box with streaming replies (FR-4, FR-5)
export default function ChatWindow({
  messages,
  isStreaming,
  loading,
  loadError,
  hasReadyFiles,
  onReload,
  onSend,
  onRetry,
  onStop,
}: ChatWindowProps) {
  const [input, setInput] = useState("");
  const [showScrollButton, setShowScrollButton] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  // True while the reader is at the bottom; stops the view jumping if they scroll up
  const stickToBottom = useRef(true);

  // Auto-grow the textarea as the student types (up to about 5 lines)
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [input]);

  // Follow new messages and streaming tokens when already near the bottom
  useEffect(() => {
    const el = scrollRef.current;
    if (el && stickToBottom.current) el.scrollTop = el.scrollHeight;
  }, [messages]);

  const handleScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const distance = el.scrollHeight - el.scrollTop - el.clientHeight;
    const atBottom = distance < 120;
    stickToBottom.current = atBottom;
    setShowScrollButton(distance > 200);
  };

  const scrollToBottom = () => {
    const el = scrollRef.current;
    if (!el) return;
    stickToBottom.current = true;
    setShowScrollButton(false);
    el.scrollTo({ top: el.scrollHeight, behavior: prefersReducedMotion() ? "auto" : "smooth" });
  };

  // Returns true when the question was accepted (so the input can be cleared)
  const send = (text: string): boolean => {
    const question = text.trim();
    if (!question || isStreaming || loading || loadError) return false;
    stickToBottom.current = true;
    setShowScrollButton(false);
    onSend(question);
    return true;
  };

  const submit = () => {
    if (!input.trim() || isStreaming || loading || loadError) return;
    if (send(input)) {
      setInput("");
      requestAnimationFrame(() => textareaRef.current?.focus());
    }
  };

  const inputDisabled = loading || Boolean(loadError);
  const statusText = loading ? "Loading your chat." : isStreaming ? "Assistant is writing an answer." : "";

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {/* Screen reader status for loading / streaming */}
      <p className="sr-only" role="status" aria-live="polite">
        {statusText}
      </p>

      <div className="relative flex min-h-0 flex-1 flex-col">
        {/* Scrollable conversation */}
        <div ref={scrollRef} onScroll={handleScroll} className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6">
            {loading && (
              <div className="space-y-6 py-2" aria-busy="true">
                <div className="flex justify-end">
                  <div className="h-10 w-2/5 animate-pulse rounded-2xl rounded-br-md bg-slate-200/80" />
                </div>
                <div className="flex gap-3">
                  <div className="h-8 w-8 shrink-0 animate-pulse rounded-xl bg-indigo-100" />
                  <div className="h-28 flex-1 animate-pulse rounded-2xl rounded-tl-md bg-slate-200/70" />
                </div>
                <div className="flex justify-end">
                  <div className="h-10 w-1/3 animate-pulse rounded-2xl rounded-br-md bg-slate-200/80" />
                </div>
                <div className="flex gap-3">
                  <div className="h-8 w-8 shrink-0 animate-pulse rounded-xl bg-indigo-100" />
                  <div className="h-20 flex-1 animate-pulse rounded-2xl rounded-tl-md bg-slate-200/70" />
                </div>
                <p className="text-center text-sm text-slate-500">Loading your chat…</p>
              </div>
            )}

            {!loading && loadError && (
              <div className="mx-auto mt-10 max-w-md rounded-2xl border border-red-200 bg-red-50 p-6 text-center">
                <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-white text-red-500 ring-1 ring-red-100">
                  <AlertCircle className="h-6 w-6" aria-hidden="true" />
                </span>
                <h2 className="mt-3 font-semibold text-slate-900">Couldn't load your chat</h2>
                <p className="mt-1 text-sm leading-relaxed text-red-700">{loadError}</p>
                <button
                  type="button"
                  onClick={onReload}
                  className="mt-4 inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-semibold text-red-700 ring-1 ring-red-200 transition-colors hover:bg-red-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2"
                >
                  <RotateCcw className="h-4 w-4" aria-hidden="true" /> Try again
                </button>
              </div>
            )}

            {!loading && !loadError && messages.length === 0 && (
              <div className="flex flex-col items-center py-10 text-center sm:py-16">
                <div className="grid h-14 w-14 place-items-center rounded-2xl bg-gradient-to-br from-indigo-500 to-indigo-600 text-white shadow-lg shadow-indigo-600/25">
                  <GraduationCap className="h-7 w-7" aria-hidden="true" />
                </div>
                <h1 className="mt-5 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
                  How can I help you study?
                </h1>
                <p className="mt-2 max-w-md text-[15px] leading-relaxed text-slate-600">
                  Ask any study question. Upload your PDF, PPTX, DOCX or TXT notes and I&apos;ll
                  answer from them with the exact page or slide.
                </p>

                <div className="mt-7 flex w-full max-w-xl flex-col gap-2 sm:grid sm:grid-cols-2">
                  {SUGGESTIONS.map((suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      onClick={() => {
                        if (send(suggestion)) {
                          requestAnimationFrame(() => textareaRef.current?.focus());
                        }
                      }}
                      className="flex items-start gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-left text-sm text-slate-700 shadow-sm transition-all hover:-translate-y-0.5 hover:border-indigo-300 hover:bg-indigo-50/50 hover:shadow focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
                    >
                      <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-indigo-500" aria-hidden="true" />
                      <span>{suggestion}</span>
                    </button>
                  ))}
                </div>

                <p
                  className={`mt-6 inline-flex max-w-md items-center gap-2 rounded-full px-3.5 py-1.5 text-xs font-medium ${
                    hasReadyFiles
                      ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-100"
                      : "bg-slate-100 text-slate-600 ring-1 ring-slate-200"
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`h-1.5 w-1.5 rounded-full ${
                      hasReadyFiles ? "bg-emerald-500" : "bg-slate-400"
                    }`}
                  />
                  {hasReadyFiles
                    ? "Your notes are ready — ask something from them."
                    : "Tip: upload your notes in the Notes panel to get answers with citations."}
                </p>
              </div>
            )}

            {!loading && !loadError && messages.length > 0 && (
              <div className="space-y-6" aria-label="Chat messages">
                {messages.map((message) => (
                  <MessageBubble
                    key={message.id}
                    message={message}
                    isStreaming={isStreaming}
                    onRetry={onRetry}
                  />
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Jump back to the newest message when the reader scrolled up */}
        {!loading && !loadError && messages.length > 0 && showScrollButton && (
          <button
            type="button"
            onClick={scrollToBottom}
            className="absolute bottom-3 left-1/2 z-10 inline-flex -translate-x-1/2 items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 shadow-lg shadow-slate-900/10 transition-colors hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
          >
            <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
            Jump to latest
          </button>
        )}
      </div>

      {/* Message box */}
      <div className="shrink-0 border-t border-slate-200 bg-white px-4 pb-3 pt-3 sm:px-6">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
          className="mx-auto flex w-full max-w-3xl items-end gap-2 rounded-2xl border border-slate-300 bg-white p-2 shadow-sm transition-colors focus-within:border-indigo-400 focus-within:ring-4 focus-within:ring-indigo-50"
        >
          <label htmlFor="chat-input" className="sr-only">
            Ask a study question
          </label>
          <textarea
            id="chat-input"
            ref={textareaRef}
            rows={1}
            value={input}
            maxLength={MAX_MESSAGE_CHARS}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              // Enter sends; Shift+Enter adds a new line. While an answer is streaming,
              // Enter leaves the text alone so a follow-up typed early is never lost.
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                submit();
              }
            }}
            placeholder={
              loading
                ? "Loading your chat…"
                : loadError
                  ? "Chat is unavailable until loading succeeds"
                  : isStreaming
                    ? "Answering… you can type your next question"
                    : "Ask a study question…"
            }
            disabled={inputDisabled}
            className="max-h-40 min-h-10 flex-1 resize-none bg-transparent px-2.5 py-2 text-[15px] leading-relaxed text-slate-900 placeholder:text-slate-500 focus:outline-none disabled:opacity-60"
          />

          {isStreaming ? (
            <button
              type="button"
              onClick={onStop}
              aria-label="Stop generating"
              title="Stop generating"
              className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-slate-900 text-white shadow-sm transition-colors hover:bg-slate-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-700 focus-visible:ring-offset-2"
            >
              <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim() || inputDisabled}
              aria-label="Send question"
              title="Send question"
              className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-indigo-600 text-white shadow-sm transition-colors hover:bg-indigo-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-400"
            >
              <ArrowUp className="h-5 w-5" aria-hidden="true" />
            </button>
          )}
        </form>

        <div className="mx-auto mt-2 flex w-full max-w-3xl items-center justify-between gap-3 px-1 text-[11px] text-slate-500">
          <p className="truncate">Enter to send · Shift + Enter for a new line</p>
          {input.length > MAX_MESSAGE_CHARS - 400 ? (
            <span
              className={`shrink-0 tabular-nums ${
                input.length >= MAX_MESSAGE_CHARS ? "font-semibold text-red-500" : ""
              }`}
            >
              {input.length} / {MAX_MESSAGE_CHARS}
            </span>
          ) : (
            <p className="hidden truncate sm:block">Answers use your uploaded notes when relevant</p>
          )}
        </div>
      </div>
    </div>
  );
}
