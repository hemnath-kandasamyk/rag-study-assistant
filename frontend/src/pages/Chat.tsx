import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  GraduationCap,
  Library,
  Loader2,
  Plus,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  ApiError,
  clearHistory,
  deleteDocument,
  fetchDocuments,
  fetchHistory,
  streamChat,
  uploadDocument,
} from "../api/client";
import ChatWindow from "../components/ChatWindow";
import ConfirmDialog from "../components/ConfirmDialog";
import FileList from "../components/FileList";
import UploadPanel from "../components/UploadPanel";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { extensionOf } from "../lib/text";
import type { ChatMessage, StudyDocument, UploadTask } from "../types";

const MAX_FILE_MB = 20; // same limit as the backend (app/config.py)
const ALLOWED_TYPES = ["pdf", "pptx", "docx", "txt"];
const OLD_TYPES = ["ppt", "doc"]; // old formats that must be saved as .pptx / .docx first

// Abort reasons so a stream that was stopped on purpose is handled differently from
// leaving the page or starting a New Chat
const STOP_REASON = "user-stopped";
const STOP_MESSAGE = "Answer stopped. This reply wasn't saved to your chat history.";
const TITLE = "Chat · RAG Study Assistant";

let counter = 0;
// Temporary React keys for messages/uploads that are not saved on the server (yet)
const nextTempId = (prefix: string) => `${prefix}-${Date.now()}-${counter++}`;

// Chat page: owns all state (messages, files, uploads) and renders the sidebar + chat window
export default function Chat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [documents, setDocuments] = useState<StudyDocument[]>([]);
  const [uploads, setUploads] = useState<UploadTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [isStreaming, setIsStreaming] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [confirmNewChat, setConfirmNewChat] = useState(false);
  const [clearingHistory, setClearingHistory] = useState(false);
  const isDesktop = useMediaQuery("(min-width: 1024px)");
  // The controller of the reply that is streaming right now (also acts as a "busy" flag)
  const streamRef = useRef<AbortController | null>(null);

  // Browser tab title for this page
  useEffect(() => {
    const previous = document.title;
    document.title = TITLE;
    return () => {
      document.title = previous;
    };
  }, []);

  // Auto-hide the toast after a few seconds
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 7000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  // Load chat history + uploaded files when the page opens (or when Retry is clicked)
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [history, docs] = await Promise.all([fetchHistory(), fetchDocuments()]);
        if (cancelled) return;
        setMessages(
          history.map((message) => ({
            id: String(message.id),
            role: message.role,
            content: message.content,
            sources: message.sources ?? [],
          })),
        );
        setDocuments(docs);
        setLoadError(null);
      } catch (error) {
        if (cancelled) return;
        setLoadError(
          error instanceof ApiError ? error.message : "Could not load your chat. Please try again.",
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [reloadKey]);

  const handleReload = useCallback(() => {
    setLoading(true);
    setLoadError(null);
    setReloadKey((key) => key + 1);
  }, []);

  // Stop any running stream when the page is closed
  useEffect(() => () => streamRef.current?.abort(), []);

  // Close the mobile notes drawer with the Escape key
  useEffect(() => {
    if (!sidebarOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setSidebarOpen(false);
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [sidebarOpen]);

  // -------------------------------------------------------------------------
  // Chat: send a question, stream the answer, stop, retry on errors, new chat
  // -------------------------------------------------------------------------

  const sendMessage = useCallback(async (text: string) => {
    const question = text.trim();
    if (!question || streamRef.current) return; // one answer at a time

    const userMessage: ChatMessage = {
      id: nextTempId("user"),
      role: "user",
      content: question,
      sources: [],
    };
    const assistantId = nextTempId("assistant");
    const assistantMessage: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      sources: [],
      pending: true,
      question, // kept so the Retry button knows what to ask again
    };

    setMessages((prev) => [...prev, userMessage, assistantMessage]);
    setIsStreaming(true);

    const controller = new AbortController();
    streamRef.current = controller;

    const updateAssistant = (update: (message: ChatMessage) => ChatMessage) => {
      setMessages((prev) => prev.map((m) => (m.id === assistantId ? update(m) : m)));
    };
    const fail = (message: string) => updateAssistant((m) => ({ ...m, pending: false, error: message }));

    try {
      await streamChat(
        question,
        {
          // Each streamed token is appended to the assistant bubble
          onToken: (token) => updateAssistant((m) => ({ ...m, content: m.content + token })),
          onDone: (sources) => updateAssistant((m) => ({ ...m, pending: false, sources })),
          onError: (message) => fail(message),
        },
        controller.signal,
      );
    } catch (error) {
      if ((error as Error).name === "AbortError") {
        // The student pressed Stop: keep the partial text visible so they can still read it
        if (controller.signal.reason === STOP_REASON) {
          updateAssistant((m) => ({ ...m, pending: false, error: STOP_MESSAGE }));
        }
        // Otherwise the page was closed or New Chat was started: nothing to update
      } else {
        // Network error, rate limit, server error... show it with a Retry button
        fail(error instanceof ApiError ? error.message : "Something went wrong. Please try again.");
      }
    } finally {
      if (streamRef.current === controller) {
        streamRef.current = null;
        setIsStreaming(false);
      }
    }
  }, []);

  const stopStreaming = useCallback(() => {
    streamRef.current?.abort(STOP_REASON);
  }, []);

  const retryMessage = useCallback(
    (failed: ChatMessage) => {
      const question = failed.question;
      if (!question || streamRef.current) return;
      // Remove the failed reply and its question, then ask again
      setMessages((prev) => {
        const index = prev.findIndex((m) => m.id === failed.id);
        if (index === -1) return prev;
        const questionBefore = index > 0 && prev[index - 1].role === "user" ? prev[index - 1].id : null;
        return prev.filter((m) => m.id !== failed.id && m.id !== questionBefore);
      });
      void sendMessage(question);
    },
    [sendMessage],
  );

  // FR-7: New Chat clears the messages (files are kept). A short confirmation protects
  // an existing conversation from an accidental click.
  const startNewChat = useCallback(async () => {
    setConfirmNewChat(false);
    if (streamRef.current) {
      streamRef.current.abort();
      streamRef.current = null;
    }
    setIsStreaming(false);
    setMessages([]);
    setSidebarOpen(false);
    setClearingHistory(true);
    try {
      await clearHistory();
    } catch (error) {
      setToast(
        error instanceof ApiError
          ? `New chat started, but the old history could not be cleared on the server: ${error.message}`
          : "New chat started, but the old history could not be cleared on the server.",
      );
    } finally {
      setClearingHistory(false);
    }
  }, []);

  const requestNewChat = useCallback(() => {
    if (clearingHistory) return;
    if (messages.length === 0) {
      void startNewChat();
    } else {
      setConfirmNewChat(true);
    }
  }, [clearingHistory, messages.length, startNewChat]);

  // -------------------------------------------------------------------------
  // Files: upload (Uploading -> Processing -> Ready / Failed), delete
  // -------------------------------------------------------------------------

  const handleFiles = useCallback(
    async (files: File[]) => {
      // Upload one file after another so statuses stay easy to follow
      for (const file of files) {
        const ext = extensionOf(file.name);
        const key = nextTempId("upload");
        const updateTask = (patch: Partial<UploadTask>) =>
          setUploads((prev) => prev.map((t) => (t.key === key ? { ...t, ...patch } : t)));
        const dismissTask = () => setUploads((prev) => prev.filter((t) => t.key !== key));

        // Quick checks in the browser for instant feedback (the server checks everything again)
        let clientError = "";
        if (OLD_TYPES.includes(ext)) {
          clientError = `Old '.${ext}' files are not supported. Save it as '.${ext}x' first.`;
        } else if (!ALLOWED_TYPES.includes(ext)) {
          clientError = "Unsupported file type. Please upload a PDF, PPTX, DOCX or TXT file.";
        } else if (file.size === 0) {
          clientError = "This file is empty. Please choose a file that contains your notes.";
        } else if (file.size > MAX_FILE_MB * 1024 * 1024) {
          clientError = `This file is too large. The maximum size is ${MAX_FILE_MB} MB.`;
        }
        if (clientError) {
          setUploads((prev) => [
            ...prev,
            { key, file_name: file.name, file_type: ext || "file", status: "Failed", progress: 0, error: clientError },
          ]);
          continue;
        }

        // FR-9: show "Uploading" with a progress bar, then "Processing"
        setUploads((prev) => [
          ...prev,
          { key, file_name: file.name, file_type: ext, status: "Uploading", progress: 0 },
        ]);

        try {
          const saved = await uploadDocument(file, {
            onProgress: (percent) => updateTask({ progress: percent }),
            onProcessing: () => updateTask({ status: "Processing", progress: 100 }),
          });
          // Ready: remove the temporary task and show the saved file as Ready
          dismissTask();
          setDocuments((prev) => [saved, ...prev.filter((d) => d.id !== saved.id)]);
        } catch (error) {
          const apiError = error instanceof ApiError ? error : new ApiError("Upload failed. Please try again.");
          if (apiError.document) {
            // Processing failed on the server: it kept a "Failed" row, show it with the reason
            const failedDoc = apiError.document;
            dismissTask();
            setDocuments((prev) => [failedDoc, ...prev.filter((d) => d.id !== failedDoc.id)]);
            setToast(`${file.name}: ${apiError.message}`);
          } else {
            // Rejected before saving (duplicate, unsupported, too large, network...) -> show inline
            updateTask({ status: "Failed", error: apiError.message });
          }
        }
      }
    },
    [],
  );

  const dismissUpload = useCallback((key: string) => {
    setUploads((prev) => prev.filter((task) => task.key !== key));
  }, []);

  const handleDeleteDocument = useCallback(async (id: number) => {
    try {
      await deleteDocument(id);
      setDocuments((prev) => prev.filter((doc) => doc.id !== id));
    } catch (error) {
      setToast(error instanceof ApiError ? error.message : "Could not delete the file. Please try again.");
    }
  }, []);

  const readyCount = documents.filter((doc) => doc.status === "Ready").length;

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-slate-50 text-slate-900">
      {/* ---------------- Top bar ---------------- */}
      <header className="flex h-16 shrink-0 items-center justify-between gap-3 border-b border-slate-200 bg-white px-3 sm:px-5">
        <div className="flex min-w-0 items-center gap-3">
          <Link
            to="/"
            className="flex min-w-0 items-center gap-2.5 rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
            title="Back to the landing page"
          >
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-indigo-600 to-indigo-500 text-white shadow-sm shadow-indigo-600/30">
              <GraduationCap className="h-5 w-5" aria-hidden="true" />
            </span>
            <span className="truncate text-[15px] font-bold tracking-tight sm:text-base">
              RAG Study Assistant
            </span>
          </Link>
          <span aria-hidden="true" className="hidden h-5 w-px bg-slate-200 md:block" />
          <span className="hidden text-xs font-medium text-slate-500 md:block">Study chat</span>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-controls="notes-panel"
            aria-expanded={sidebarOpen}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 shadow-sm transition-colors hover:border-indigo-200 hover:bg-slate-50 hover:text-indigo-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 lg:hidden"
          >
            <Library className="h-4 w-4" aria-hidden="true" />
            Notes
            {readyCount > 0 && (
              <span className="rounded-full bg-emerald-100 px-1.5 text-[11px] font-semibold text-emerald-700">
                {readyCount}
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={requestNewChat}
            disabled={clearingHistory}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {clearingHistory ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Plus className="h-4 w-4" aria-hidden="true" />
            )}
            New Chat
          </button>
        </div>
      </header>

      <div className="relative flex min-h-0 flex-1">
        {/* Dark overlay behind the mobile sidebar */}
        {sidebarOpen && (
          <div
            className="fixed inset-0 z-20 bg-slate-900/40 backdrop-blur-[1px] lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-hidden="true"
          />
        )}

        {/* ---------------- Sidebar: upload panel + file list ---------------- */}
        <aside
          id="notes-panel"
          aria-label="Your notes"
          inert={!isDesktop && !sidebarOpen}
          className={`fixed inset-y-0 left-0 z-30 flex w-80 max-w-[86vw] flex-col border-r border-slate-200 bg-white shadow-xl transition-transform duration-200 lg:static lg:z-auto lg:w-80 lg:shrink-0 lg:translate-x-0 lg:shadow-none lg:transition-none ${
            sidebarOpen ? "translate-x-0" : "-translate-x-full"
          }`}
        >
          <div className="flex h-14 items-center justify-between border-b border-slate-200 px-4 lg:hidden">
            <span className="text-sm font-semibold text-slate-900">Your notes</span>
            <button
              type="button"
              onClick={() => setSidebarOpen(false)}
              aria-label="Close notes panel"
              className="rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            >
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>

          <div className="min-h-0 flex-1 space-y-5 overflow-y-auto p-4">
            <UploadPanel onFiles={(files) => void handleFiles(files)} />

            <FileList
              documents={documents}
              uploads={uploads}
              onDelete={handleDeleteDocument}
              onDismissUpload={dismissUpload}
            />

            <p className="flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs leading-relaxed text-slate-500">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" aria-hidden="true" />
              <span>
                Only the parts of your notes needed to answer a question are sent to Groq (AI). No
                login: files and chats belong to this browser session.
              </span>
            </p>
          </div>
        </aside>

        {/* ---------------- Chat area ---------------- */}
        <main className="flex min-w-0 flex-1 flex-col">
          <ChatWindow
            messages={messages}
            isStreaming={isStreaming}
            loading={loading}
            loadError={loadError}
            hasReadyFiles={readyCount > 0}
            onReload={handleReload}
            onSend={(text) => {
              setSidebarOpen(false);
              void sendMessage(text);
            }}
            onRetry={retryMessage}
            onStop={stopStreaming}
          />
        </main>
      </div>

      {/* ---------------- Confirmation before clearing the chat ---------------- */}
      <ConfirmDialog
        open={confirmNewChat}
        title="Start a new chat?"
        message="This clears the current conversation from your history. Your uploaded notes and files are kept."
        confirmLabel="Start new chat"
        onConfirm={() => void startNewChat()}
        onCancel={() => setConfirmNewChat(false)}
      />

      {/* ---------------- Toast for file / server notices ---------------- */}
      {toast && (
        <div
          role="alert"
          className="fixed left-1/2 top-16 z-[60] flex w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 items-start gap-3 rounded-xl border border-red-200 bg-white px-4 py-3 text-sm text-slate-700 shadow-xl shadow-slate-900/10"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" aria-hidden="true" />
          <span className="min-w-0 flex-1 break-words">{toast}</span>
          <button
            type="button"
            onClick={() => setToast(null)}
            aria-label="Dismiss message"
            className="shrink-0 rounded-md p-0.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      )}
    </div>
  );
}
