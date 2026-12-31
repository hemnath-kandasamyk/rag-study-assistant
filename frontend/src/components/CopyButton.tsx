import { useEffect, useRef, useState } from "react";
import { Check, Copy } from "lucide-react";
import { copyText } from "../lib/clipboard";

interface CopyButtonProps {
  text: string;
  /** Accessible name, e.g. "Copy answer" */
  label: string;
  /** Optional visible text next to the icon */
  showText?: boolean;
  /** Dark style for code block headers, light style for answer footers */
  tone?: "light" | "dark";
  className?: string;
}

// Small copy-to-clipboard button with a short "Copied" confirmation (and a screen reader message)
export default function CopyButton({
  text,
  label,
  showText = false,
  tone = "light",
  className = "",
}: CopyButtonProps) {
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState(false);
  const timer = useRef<number | null>(null);

  useEffect(
    () => () => {
      if (timer.current !== null) window.clearTimeout(timer.current);
    },
    [],
  );

  const handleCopy = async () => {
    const ok = await copyText(text);
    setCopied(ok);
    setFailed(!ok);
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      setCopied(false);
      setFailed(false);
    }, 2000);
  };

  const toneClass =
    tone === "dark"
      ? "text-slate-300 hover:bg-white/10 hover:text-white focus-visible:ring-offset-slate-900"
      : "text-slate-500 hover:bg-slate-100 hover:text-slate-800 focus-visible:ring-offset-white";

  return (
    <button
      type="button"
      onClick={() => void handleCopy()}
      aria-label={copied ? `${label} (copied)` : label}
      title={failed ? "Could not copy. Select the text and copy it manually." : label}
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-1.5 py-1 text-xs font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 ${toneClass} ${className}`}
    >
      {copied ? (
        <Check className="h-3.5 w-3.5 text-emerald-500" aria-hidden="true" />
      ) : (
        <Copy className="h-3.5 w-3.5" aria-hidden="true" />
      )}
      {showText && <span>{copied ? "Copied" : failed ? "Copy failed" : "Copy"}</span>}
      <span className="sr-only" role="status" aria-live="polite">
        {copied ? "Copied to clipboard" : failed ? "Could not copy to clipboard" : ""}
      </span>
    </button>
  );
}
