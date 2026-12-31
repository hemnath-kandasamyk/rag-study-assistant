import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
// Dark theme for code blocks highlighted by rehype-highlight
import "highlight.js/styles/github-dark.css";
import "./index.css";
import App from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
