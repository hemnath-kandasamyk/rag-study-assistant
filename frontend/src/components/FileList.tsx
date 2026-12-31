import { useState } from "react";
import {
  CheckCircle2,
  FileText,
  FileType2,
  FolderOpen,
  Loader2,
  Presentation,
  Trash2,
  X,
  XCircle,
} from "lucide-react";
import type { StudyDocument, UploadTask } from "../types";

interface FileListProps {
  documents: StudyDocument[];
  uploads: UploadTask[];
  onDelete: (id: number) => Promise<void>;
  onDismissUpload: (key: string) => void;
}

// Icon and colors for each supported file type
function fileBadge(fileType: string) {
  switch (fileType.toLowerCase()) {
    case "pdf":
      return { Icon: FileText, className: "bg-red-50 text-red-600 ring-red-100" };
    case "pptx":
      return { Icon: Presentation, className: "bg-orange-50 text-orange-600 ring-orange-100" };
    case "docx":
      return { Icon: FileType2, className: "bg-blue-50 text-blue-600 ring-blue-100" };
    default:
      return { Icon: FileText, className: "bg-slate-100 text-slate-600 ring-slate-200" };
  }
}

// A file that is uploading / processing right now, or failed validation
function UploadRow({ task, onDismiss }: { task: UploadTask; onDismiss: (key: string) => void }) {
  const { Icon, className } = fileBadge(task.file_type);
  const failed = task.status === "Failed";

  return (
    <li
      className={`animate-enter rounded-xl border p-3 ${
        failed ? "border-red-200 bg-red-50/40" : "border-slate-200 bg-white"
      }`}
    >
      <div className="flex items-start gap-2.5">
        <span
          aria-hidden="true"
          className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg ring-1 ${className}`}
        >
          <Icon className="h-4 w-4" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-slate-800" title={task.file_name}>
            {task.file_name}
          </p>

          {task.status === "Uploading" && (
            <>
              <p className="mt-0.5 text-xs text-slate-500">Uploading… {task.progress}%</p>
              <div
                className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100"
                role="progressbar"
                aria-label={`Uploading ${task.file_name}`}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={task.progress}
              >
                <div
                  className="h-full rounded-full bg-indigo-500 transition-[width] duration-150"
                  style={{ width: `${Math.max(4, task.progress)}%` }}
                />
              </div>
            </>
          )}

          {task.status === "Processing" && (
            <p className="mt-0.5 flex items-center gap-1.5 text-xs text-amber-700">
              <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
              Processing… extracting and embedding text
            </p>
          )}

          {failed && (
            <p className="mt-0.5 flex items-start gap-1 text-xs leading-relaxed text-red-700">
              <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{task.error ?? "Upload failed. Please try again."}</span>
            </p>
          )}
        </div>

        {failed && (
          <button
            type="button"
            onClick={() => onDismiss(task.key)}
            aria-label={`Dismiss ${task.file_name}`}
            title="Dismiss"
            className="rounded-md p-1 text-slate-500 transition-colors hover:bg-red-50 hover:text-red-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        )}
      </div>
    </li>
  );
}

// A file saved on the server, with its status and a delete button (with inline confirmation)
function DocumentRow({
  doc,
  onDelete,
}: {
  doc: StudyDocument;
  onDelete: (id: number) => Promise<void>;
}) {
  const [deleting, setDeleting] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const { Icon, className } = fileBadge(doc.file_type);

  const handleDelete = async () => {
    setDeleting(true);
    await onDelete(doc.id);
    setDeleting(false);
    setConfirming(false);
  };

  return (
    <li className="animate-enter rounded-xl border border-slate-200 bg-white p-3 transition-colors hover:border-slate-300">
      <div className="flex items-start gap-2.5">
        <span
          aria-hidden="true"
          title={doc.file_type.toUpperCase()}
          className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg ring-1 ${className}`}
        >
          <Icon className="h-4 w-4" />
        </span>

        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-slate-800" title={doc.file_name}>
            {doc.file_name}
          </p>
          <div className="mt-0.5 text-xs">
            {doc.status === "Ready" && (
              <span className="inline-flex items-center gap-1 font-medium text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" /> Ready
              </span>
            )}
            {doc.status === "Processing" && (
              <span className="inline-flex items-center gap-1 font-medium text-amber-700">
                <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" /> Processing…
              </span>
            )}
            {doc.status === "Failed" && (
              <span
                className="inline-flex items-center gap-1 font-medium text-red-700"
                title="Processing failed. Delete this file and upload it again."
              >
                <XCircle className="h-3.5 w-3.5" aria-hidden="true" /> Failed · remove and try again
              </span>
            )}
          </div>
        </div>

        {!confirming && (
          <button
            type="button"
            onClick={() => setConfirming(true)}
            disabled={deleting}
            aria-label={`Delete ${doc.file_name}`}
            title="Delete file and its vectors"
            className="rounded-md p-1.5 text-slate-500 transition-colors hover:bg-red-50 hover:text-red-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {deleting ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Trash2 className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        )}
      </div>

      {confirming && (
        <div className="mt-2.5 flex flex-wrap items-center gap-2 rounded-lg bg-red-50 px-2.5 py-2 text-xs text-red-800 ring-1 ring-red-100">
          <span className="min-w-0 flex-1 leading-relaxed">
            Delete this file? Its notes will no longer be used in answers.
          </span>
          <button
            type="button"
            onClick={() => void handleDelete()}
            disabled={deleting}
            className="inline-flex items-center gap-1 rounded-md bg-red-600 px-2.5 py-1 font-semibold text-white transition-colors hover:bg-red-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2 disabled:opacity-60"
          >
            {deleting && <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />}
            {deleting ? "Deleting…" : "Delete"}
          </button>
          <button
            type="button"
            onClick={() => setConfirming(false)}
            disabled={deleting}
            className="rounded-md border border-red-200 bg-white px-2.5 py-1 font-semibold text-red-700 transition-colors hover:bg-red-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500 disabled:opacity-60"
          >
            Cancel
          </button>
        </div>
      )}
    </li>
  );
}

// "Your files" section: in-progress uploads first, then saved documents
export default function FileList({ documents, uploads, onDelete, onDismissUpload }: FileListProps) {
  const empty = documents.length === 0 && uploads.length === 0;
  const readyCount = documents.filter((doc) => doc.status === "Ready").length;

  return (
    <section aria-labelledby="files-heading">
      <div className="flex items-center justify-between">
        <h2 id="files-heading" className="text-sm font-semibold text-slate-900">
          Your files
        </h2>
        {documents.length > 0 && (
          <span
            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
              readyCount > 0
                ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-100"
                : "bg-slate-100 text-slate-600"
            }`}
          >
            {readyCount > 0
              ? `${readyCount} ready`
              : `${documents.length} ${documents.length === 1 ? "file" : "files"}`}
          </span>
        )}
      </div>

      {empty ? (
        <div className="mt-2 rounded-xl border border-dashed border-slate-200 bg-slate-50/50 p-4 text-center">
          <FolderOpen className="mx-auto h-6 w-6 text-slate-300" aria-hidden="true" />
          <p className="mt-2 text-xs leading-relaxed text-slate-500">
            No files yet. Upload your notes and answers will cite the exact page or slide.
          </p>
        </div>
      ) : (
        <ul className="mt-2 space-y-2">
          {uploads.map((task) => (
            <UploadRow key={task.key} task={task} onDismiss={onDismissUpload} />
          ))}
          {documents.map((doc) => (
            <DocumentRow key={doc.id} doc={doc} onDelete={onDelete} />
          ))}
        </ul>
      )}
    </section>
  );
}
