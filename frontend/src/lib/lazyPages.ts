import { lazy } from "react";

// The chat page (Markdown renderer, syntax highlighting...) is loaded on demand, so the
// landing page stays small and opens instantly. Hovering "Start Studying" preloads it.
const loadChatPage = () => import("../pages/Chat");

export const ChatPage = lazy(loadChatPage);

export function preloadChatPage(): void {
  void loadChatPage();
}
