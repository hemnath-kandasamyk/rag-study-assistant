import { AlertCircle, Info, RotateCcw, Sparkles } from "lucide-react";
import ReactMarkdown from "react-markdown";
import type { Components } from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import { isGeneralAnswer } from "../lib/text";
import type { ChatMessage } from "../types";
import CodeBlock from "./CodeBlock";
import CopyButton from "./CopyButton";
import SourceBadge from "./SourceBadge";

interface MessageBubbleProps {
  message: ChatMessage;
  isStreaming: boolean;
  onRetry: (message: ChatMessage) => void;
}

// Links in answers open in a new tab. "node" is dropped so it is not added to the DOM.
const markdownComponents: Components = {
  a: ({ node, ...props }) => {
    void node;
    return <a {...props} target="_blank" rel="noopener noreferrer" />;
  },
  pre: ({ children }) => <CodeBlock>{children}</CodeBlock>,
};

// Three bouncing dots shown while waiting for the first word of an answer
function TypingDots() {
  return (
    <span className="flex items-center gap-1 py-1.5" role="status" aria-label="Assistant is thinking">
      <span className="h-2 w-2 animate-bounce rounded-full bg-indigo-400 [animation-delay:-0.3s]" />
      <span className="h-2 w-2 animate-bounce rounded-full bg-indigo-400 [animation-delay:-0.15s]" />
      <span className="h-2 w-2 animate-bounce rounded-full bg-indigo-400" />
    </span>
  );
}

// One chat bubble: user messages on the right, assistant answers (Markdown) on the left
export default function MessageBubble({ message, isStreaming, onRetry }: MessageBubbleProps) {
  if (message.role === "user") {
    return (
      <div className="animate-enter flex justify-end">
        <div className="max-w-[88%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-indigo-600 px-4 py-2.5 text-[15px] leading-relaxed text-white shadow-sm shadow-indigo-600/10 sm:max-w-[80%]">
          {message.content}
        </div>
      </div>
    );
  }

  const hasText = message.content.trim().length > 0;
  const showTyping = message.pending && !hasText;
  const showBubble = showTyping || hasText;
  // A general answer ("This isn't in your notes. ...") is clearly labelled and never cited
  const general = !message.pending && hasText && message.sources.length === 0 && isGeneralAnswer(message.content);
  const showFooter = !message.pending && hasText;

  return (
    <div className="animate-enter flex gap-2.5 sm:gap-3">
      <div
        aria-hidden="true"
        className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-indigo-500 to-indigo-600 text-white shadow-sm shadow-indigo-600/20"
      >
        <Sparkles className="h-4 w-4" />
      </div>

      <div className="min-w-0 flex-1">
        {showBubble && (
          <div
            className={`rounded-2xl rounded-tl-md border px-4 py-3 shadow-sm ${
              general
                ? "border-dashed border-slate-300 bg-slate-50/80"
                : "border-slate-200 bg-white"
            }`}
          >
            {showTyping ? (
              <TypingDots />
            ) : (
              <div className="markdown break-words text-[15px] leading-relaxed text-slate-800">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  rehypePlugins={[rehypeHighlight]}
                  components={markdownComponents}
                >
                  {message.content}
                </ReactMarkdown>
                {message.pending && (
                  <span
                    className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-indigo-500 align-text-bottom"
                    aria-hidden="true"
                  />
                )}
              </div>
            )}
          </div>
        )}

        {/* Sources, "general answer" label and a copy button */}
        {showFooter && (
          <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1.5">
            {general && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] font-semibold text-amber-800">
                <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                General answer · not from your notes
              </span>
            )}

            {message.sources.length > 0 && (
              <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                <span className="mr-0.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  Sources
                </span>
                {message.sources.map((source) => (
                  <SourceBadge
                    key={`${source.doc_id}-${source.page_or_slide}-${source.unit}`}
                    source={source}
                  />
                ))}
              </div>
            )}

            <CopyButton text={message.content} label="Copy answer" showText className="-ml-1.5" />
          </div>
        )}

        {/* Friendly error with a Retry button (reliability requirement) */}
        {message.error && (
          <div
            className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="min-w-0 flex-1">{message.error}</span>
            {message.question && (
              <button
                type="button"
                onClick={() => onRetry(message)}
                disabled={isStreaming}
                className="inline-flex items-center gap-1.5 rounded-lg bg-white px-2.5 py-1 text-xs font-semibold text-red-700 ring-1 ring-red-200 transition-colors hover:bg-red-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" /> Retry
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
