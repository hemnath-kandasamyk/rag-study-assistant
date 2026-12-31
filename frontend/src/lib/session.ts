// The browser generates a random session id once and keeps it in localStorage.
// It is sent as the X-Session-Id header with every API call, so each visitor's
// files and chats stay separate without any login (FR-10, PRD section 10).
const STORAGE_KEY = "rag-study-assistant-session-id";

// Used when localStorage is blocked (private mode, strict privacy settings)
let memorySessionId: string | null = null;

function createSessionId(): string {
  // crypto.randomUUID works on localhost and HTTPS in all modern browsers
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  // Simple fallback for older browsers or non-secure contexts
  return `s-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

export function getSessionId(): string {
  let stored: string | null = null;
  try {
    stored = window.localStorage.getItem(STORAGE_KEY);
  } catch {
    // Storage is unavailable: fall back to the id kept for this page load
  }
  if (stored) return stored;
  if (memorySessionId) return memorySessionId;

  const id = createSessionId();
  memorySessionId = id;
  try {
    window.localStorage.setItem(STORAGE_KEY, id);
  } catch {
    // Keep using the in-memory id for this page load
  }
  return id;
}
