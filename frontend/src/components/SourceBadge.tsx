import { FileText } from "lucide-react";
import type { Source } from "../types";

// Small chip that shows where an answer came from, e.g. "DBMS_Unit2.pptx, Slide 7"
export default function SourceBadge({ source }: { source: Source }) {
  return (
    <span
      title={`From your notes: ${source.label}`}
      className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 transition-colors hover:border-indigo-300 hover:bg-indigo-100"
    >
      <FileText className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span className="truncate">{source.label}</span>
    </span>
  );
}
