// Shared TypeScript types used by the API client and the UI components.

export type Role = "user" | "assistant";

// A citation shown under an answer, e.g. "DBMS_Unit2.pptx, Slide 7"
export interface Source {
  doc_id: number;
  file_name: string;
  page_or_slide: number;
  unit: string; // "Slide", "Page" or "Part"
  label: string;
}

// One chat bubble in the UI
export interface ChatMessage {
  id: string; // local React key (server id or a temporary id)
  role: Role;
  content: string;
  sources: Source[];
  pending?: boolean; // true while the assistant reply is still streaming
  error?: string; // friendly error message when something failed
  question?: string; // assistant messages only: the question being answered (used by Retry)
}

// Status shown for a file (FR-9)
export type DocumentStatus = "Uploading" | "Processing" | "Ready" | "Failed";

// A file saved on the server (GET /api/documents)
export interface StudyDocument {
  id: number;
  file_name: string;
  file_type: string;
  status: DocumentStatus;
  created_at: string;
}

// A file that is uploading / processing right now in this browser tab
export interface UploadTask {
  key: string;
  file_name: string;
  file_type: string;
  status: "Uploading" | "Processing" | "Failed";
  progress: number; // 0..100 while uploading
  error?: string;
}

// Events streamed by POST /api/chat
export type ChatStreamEvent =
  | { type: "token"; content: string }
  | { type: "done"; sources: Source[] }
  | { type: "error"; message: string };

// Message shape returned by GET /api/chat/history
export interface HistoryMessage {
  id: number;
  role: Role;
  content: string;
  sources: Source[];
  created_at: string;
}
