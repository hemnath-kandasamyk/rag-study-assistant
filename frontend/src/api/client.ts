// All calls to the FastAPI backend live here.
// In development, Vite forwards "/api" to http://127.0.0.1:8000 (see vite.config.ts).
// For deployments where the API lives on another origin, set VITE_API_BASE_URL at build time
// (for example https://api.example.com/api).

import { getSessionId } from "../lib/session";
import type { ChatStreamEvent, HistoryMessage, Source, StudyDocument } from "../types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/+$/, "");
const REQUEST_TIMEOUT_MS = 25_000;

const NETWORK_ERROR =
  "Can't reach the server. Check your connection and make sure the backend is running, then try again.";
const TIMEOUT_ERROR = "The server took too long to respond. Please try again.";

// An error whose message is safe to show directly to the student
export class ApiError extends Error {
  status: number;
  document?: StudyDocument; // set when the server saved a "Failed" file row

  constructor(message: string, status = 0, document?: StudyDocument) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.document = document;
  }
}

// Every request carries the session id header
function requestHeaders(extra: Record<string, string> = {}): Record<string, string> {
  return { "X-Session-Id": getSessionId(), ...extra };
}

// fetch with a timeout, turning network failures and timeouts into friendly ApiErrors
async function fetchWithTimeout(url: string, init: RequestInit = {}): Promise<Response> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw new ApiError(TIMEOUT_ERROR);
    throw new ApiError(NETWORK_ERROR);
  } finally {
    window.clearTimeout(timer);
  }
}

// FastAPI sends errors as {"detail": "..."} or {"detail": {"message": "...", "document": {...}}}
async function readErrorBody(
  response: Response,
): Promise<{ message: string; document?: StudyDocument }> {
  try {
    const body = (await response.json()) as {
      detail?: string | { message?: string; document?: StudyDocument };
    };
    if (typeof body.detail === "string") {
      return { message: body.detail };
    }
    if (body.detail && typeof body.detail === "object" && typeof body.detail.message === "string") {
      return { message: body.detail.message, document: body.detail.document };
    }
  } catch {
    // The body was not JSON; fall through to the generic message
  }
  if (response.status === 429) {
    return { message: "Too many requests. Please wait a moment and try again." };
  }
  if (response.status === 502 || response.status === 503 || response.status === 504) {
    return { message: "The server is not available right now. Please try again in a moment." };
  }
  return { message: `Request failed (HTTP ${response.status}). Please try again.` };
}

// ---------------------------------------------------------------------------
// Chat history
// ---------------------------------------------------------------------------

export async function fetchHistory(): Promise<HistoryMessage[]> {
  const response = await fetchWithTimeout(`${API_BASE}/chat/history`, { headers: requestHeaders() });
  if (!response.ok) {
    const error = await readErrorBody(response);
    throw new ApiError(error.message, response.status);
  }
  return (await response.json()) as HistoryMessage[];
}

export async function clearHistory(): Promise<void> {
  const response = await fetchWithTimeout(`${API_BASE}/chat/history`, {
    method: "DELETE",
    headers: requestHeaders(),
  });
  if (!response.ok) {
    const error = await readErrorBody(response);
    throw new ApiError(error.message, response.status);
  }
}

// ---------------------------------------------------------------------------
// Chat (streaming reply over Server-Sent Events)
// ---------------------------------------------------------------------------

export interface ChatCallbacks {
  onToken: (token: string) => void;
  onDone: (sources: Source[]) => void;
  onError: (message: string) => void;
}

export async function streamChat(
  message: string,
  callbacks: ChatCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/chat`, {
      method: "POST",
      headers: requestHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ message }),
      signal,
    });
  } catch (error) {
    if ((error as Error).name === "AbortError") {
      throw error; // stopped on purpose (Stop button / New Chat / leaving the page)
    }
    throw new ApiError(NETWORK_ERROR);
  }

  if (!response.ok) {
    const error = await readErrorBody(response);
    throw new ApiError(error.message, response.status);
  }
  if (!response.body) {
    throw new ApiError("Your browser does not support streaming replies. Please use a newer browser.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finished = false; // true once we received a "done" or "error" event

  const handleLine = (rawLine: string) => {
    const line = rawLine.trim();
    if (!line.startsWith("data:")) return;
    const payload = line.slice(5).trim();
    if (!payload) return;

    let event: ChatStreamEvent;
    try {
      event = JSON.parse(payload) as ChatStreamEvent;
    } catch {
      return; // ignore a malformed line instead of breaking the whole reply
    }

    if (event.type === "token") {
      callbacks.onToken(event.content);
    } else if (event.type === "done") {
      finished = true;
      callbacks.onDone(event.sources ?? []);
    } else if (event.type === "error") {
      finished = true;
      callbacks.onError(event.message);
    }
  };

  // Server-Sent Events are separated by a blank line ("\n\n")
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let separator = buffer.indexOf("\n\n");
    while (separator !== -1) {
      const rawEvent = buffer.slice(0, separator);
      buffer = buffer.slice(separator + 2);
      rawEvent.split("\n").forEach(handleLine);
      separator = buffer.indexOf("\n\n");
    }
  }
  // Flush any characters still held by the streaming decoder, then handle a last event
  // that arrived without a trailing blank line
  buffer += decoder.decode();
  if (buffer.trim()) {
    buffer.split("\n").forEach(handleLine);
  }

  if (!finished) {
    throw new ApiError("The connection was interrupted before the answer finished. Please try again.");
  }
}

// ---------------------------------------------------------------------------
// Documents: list, upload (with progress), delete
// ---------------------------------------------------------------------------

export async function fetchDocuments(): Promise<StudyDocument[]> {
  const response = await fetchWithTimeout(`${API_BASE}/documents`, { headers: requestHeaders() });
  if (!response.ok) {
    const error = await readErrorBody(response);
    throw new ApiError(error.message, response.status);
  }
  return (await response.json()) as StudyDocument[];
}

export async function deleteDocument(id: number): Promise<void> {
  const response = await fetchWithTimeout(`${API_BASE}/documents/${id}`, {
    method: "DELETE",
    headers: requestHeaders(),
  });
  if (!response.ok) {
    const error = await readErrorBody(response);
    throw new ApiError(error.message, response.status);
  }
}

export interface UploadCallbacks {
  onProgress: (percent: number) => void; // bytes sent to the server (0..100)
  onProcessing: () => void; // upload finished; the server is now extracting and embedding
}

// XMLHttpRequest is used instead of fetch because it reports upload progress
export function uploadDocument(file: File, callbacks: UploadCallbacks): Promise<StudyDocument> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/documents`);
    xhr.setRequestHeader("X-Session-Id", getSessionId());

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        callbacks.onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };
    // All bytes reached the server: the status changes from "Uploading" to "Processing"
    xhr.upload.onload = () => callbacks.onProcessing();

    xhr.onerror = () => reject(new ApiError(NETWORK_ERROR));
    xhr.onabort = () => reject(new ApiError("The upload was cancelled."));
    xhr.ontimeout = () => reject(new ApiError("The upload timed out. Please try again."));

    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        // not JSON
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(body as StudyDocument);
        return;
      }

      const detail = (body as { detail?: string | { message?: string; document?: StudyDocument } } | null)
        ?.detail;
      if (typeof detail === "string") {
        reject(new ApiError(detail, xhr.status));
        return;
      }
      if (detail && typeof detail === "object" && typeof detail.message === "string") {
        reject(new ApiError(detail.message, xhr.status, detail.document));
        return;
      }
      if (xhr.status === 429) {
        reject(new ApiError("Too many uploads. Please wait a moment and try again.", xhr.status));
        return;
      }
      if (xhr.status === 413) {
        reject(new ApiError("This file is too large to upload.", xhr.status));
        return;
      }
      reject(new ApiError(`Upload failed (HTTP ${xhr.status}). Please try again.`, xhr.status));
    };

    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}
