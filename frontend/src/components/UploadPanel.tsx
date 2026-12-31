import { useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { UploadCloud } from "lucide-react";

interface UploadPanelProps {
  onFiles: (files: File[]) => void;
}

// Drag-and-drop box + file picker for PDF, PPTX, DOCX and TXT notes (FR-8)
export default function UploadPanel({ onFiles }: UploadPanelProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handlePicked = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []);
    if (files.length > 0) onFiles(files);
    event.target.value = ""; // allow picking the same file again
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    const files = Array.from(event.dataTransfer.files ?? []);
    if (files.length > 0) onFiles(files);
  };

  return (
    <section aria-labelledby="upload-heading">
      <h2 id="upload-heading" className="text-sm font-semibold text-slate-900">
        Upload notes
      </h2>

      <div
        onDragOver={(event) => {
          event.preventDefault();
          event.dataTransfer.dropEffect = "copy";
          setDragging(true);
        }}
        onDragLeave={(event) => {
          // Only stop highlighting when the pointer really left the drop zone
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
            setDragging(false);
          }
        }}
        onDrop={handleDrop}
        className={`mt-2 rounded-xl border-2 border-dashed p-4 text-center transition-colors ${
          dragging
            ? "border-indigo-500 bg-indigo-50 ring-4 ring-indigo-100"
            : "border-slate-300 bg-slate-50/80"
        }`}
      >
        <span
          aria-hidden="true"
          className={`mx-auto grid h-11 w-11 place-items-center rounded-xl transition-colors ${
            dragging ? "bg-indigo-100 text-indigo-600" : "bg-white text-slate-400 ring-1 ring-slate-200"
          }`}
        >
          <UploadCloud className="h-5 w-5" />
        </span>
        <p className="mt-2.5 text-sm text-slate-600">
          {dragging ? "Drop your files to upload" : "Drag & drop your notes here, or"}
        </p>
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className="mt-2 inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
        >
          Choose files
        </button>
        <p id="upload-hint" className="mt-3 text-xs leading-relaxed text-slate-500">
          PDF, PPTX, DOCX or TXT · up to 20 MB each
          <br />
          <span className="text-slate-500">Scanned images and handwriting aren&apos;t read.</span>
        </p>
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.pptx,.docx,.txt"
          multiple
          className="hidden"
          tabIndex={-1}
          aria-label="Choose files to upload"
          aria-describedby="upload-hint"
          onChange={handlePicked}
        />
      </div>
    </section>
  );
}
