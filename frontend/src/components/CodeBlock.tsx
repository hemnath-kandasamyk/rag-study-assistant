import { Children, isValidElement } from "react";
import type { ReactNode } from "react";
import CopyButton from "./CopyButton";

/** Collect the plain text inside a React tree (the highlighted code spans). */
function textOf(node: ReactNode): string {
  if (node === null || node === undefined || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (isValidElement<{ children?: ReactNode }>(node)) return textOf(node.props.children);
  return "";
}

/**
 * Wrapper for Markdown fenced code blocks: a small header with the language name and a
 * Copy button, then the highlighted code rendered by rehype-highlight.
 */
export default function CodeBlock({ children }: { children: ReactNode }) {
  const codeElement = Children.toArray(children).find(isValidElement);
  const className =
    codeElement && isValidElement<{ className?: string }>(codeElement)
      ? (codeElement.props.className ?? "")
      : "";
  const match = /language-([\w+#.-]+)/.exec(className);
  const language = match ? match[1] : "";
  const code = textOf(children).replace(/\n$/, "");

  return (
    <div className="code-block my-3 overflow-hidden rounded-xl border border-slate-800 bg-slate-900 shadow-sm">
      <div className="flex items-center justify-between gap-2 border-b border-slate-800 bg-slate-900 py-1 pl-4 pr-1.5">
        <span className="select-none text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          {language || "Code"}
        </span>
        <CopyButton text={code} label="Copy code" tone="dark" />
      </div>
      <pre>{children}</pre>
    </div>
  );
}
