// Small text helpers shared by the UI.

/**
 * True when an answer starts with the required "This isn't in your notes." sentence.
 * Mirrors the backend check (services/llm.py: says_not_in_notes) and ignores leading
 * whitespace, Markdown markers and curly apostrophes. Such an answer is a general
 * answer, not one taken from the student's notes.
 */
export function isGeneralAnswer(text: string): boolean {
  const start = text
    .replace(/^[\s*#>_]+/, "")
    .replace(/\u2019/g, "'")
    .toLowerCase();
  return start.startsWith("this isn't in your notes");
}

/** The file extension in lower case, without the dot ("" when there is none). */
export function extensionOf(fileName: string): string {
  const dot = fileName.lastIndexOf(".");
  return dot === -1 ? "" : fileName.slice(dot + 1).toLowerCase();
}
