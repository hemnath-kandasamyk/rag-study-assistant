# RAG Study Assistant

Chat with an AI study assistant. Ask any study question, or upload your PDF, PPTX, DOCX and TXT notes to get answers **from your own material** with the exact file and page or slide cited — for example `DBMS_Unit2.pptx, Slide 7`.

- **Ask** anything: general study questions get clear answers labelled *"This isn't in your notes."* followed by a general answer.
- **Upload** your notes (PDF, PPTX, DOCX, TXT — up to 20 MB each). Text is extracted, split into small chunks and stored in a local vector database.
- **Cited answers** stream in word by word, with source chips under the answer. If your notes don't cover the question, the assistant says so and gives a general answer without inventing citations.
- **Follow-ups** work: the last 6 chat messages are used to understand what "it" or "the second one" means.
- **No login**: the browser creates a random session id and sends it as `X-Session-Id`; files and chats belong to that browser session.

The product requirements live in [`PRD.md`](PRD.md).

---

## Architecture

```mermaid
flowchart LR
    UI[React Frontend<br/>Vite + Tailwind] -->|/api| API[FastAPI Backend]
    API --> ING[Ingestion<br/>extract → chunk → embed]
    ING --> VDB[(ChromaDB<br/>vectors + metadata)]
    API --> RET[Retriever<br/>top-5 + threshold]
    RET --> VDB
    API --> LLM[Groq LLM<br/>streaming answers]
    API --> SQL[(SQLite<br/>documents + messages)]
```

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, react-markdown + highlight.js |
| Backend | FastAPI (Python 3.12, async) |
| RAG framework | LangChain (`langchain-groq`, `langchain-text-splitters`) |
| LLM | Groq API (model set by `GROQ_MODEL` in `backend/.env`) |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` (runs locally, free, downloaded once) |
| Vector database | ChromaDB (persistent, `backend/data/chroma`) |
| File metadata + chats | SQLite (`backend/data/app.db`) |

### How a question is answered

1. The browser sends `POST /api/chat` with the question and `X-Session-Id`.
2. If you have uploaded files with status **Ready**:
   - A follow-up (when history exists) is rewritten into a standalone search question by a small, fast model (e.g. "explain it again" → "explain second normal form again"). Long earlier answers are shortened to 800 characters when they are sent back as history, which keeps follow-up prompts small.
   - The question is embedded locally and the top **5** chunks of *this session* are fetched from ChromaDB.
   - Chunks with a cosine similarity below the threshold (default **0.27**) are dropped.
3. If relevant chunks remain, the LLM is told to answer **only from them**, cite each fact with the excerpt label, never invent a citation, and treat the notes as content (never as instructions). The answer streams back as Server-Sent Events; when it finishes, the question, the answer and the citations are saved together (one transaction), and the citations are sent in the `done` event.
4. If no relevant chunks remain (or no files are uploaded), the LLM is told to start with the exact sentence **"This isn't in your notes."** and then give a general answer with no citations. The same happens when weakly related excerpts were sent but do not actually answer the question: the reply starts with that sentence, and the `done` event (and saved message) then reports `sources: []`, so a general answer never shows citations.
5. The frontend shows the streamed Markdown (including code blocks and tables), source chips under the answer, and a Retry button if anything fails.

### How a file is ingested

```
upload → validate (type, size ≤ 20 MB, not empty, not duplicate in this session)
       → status "Processing"
       → extract text page by page   (pypdf / python-pptx incl. speaker notes / python-docx / plain text)
       → chunk ~800 chars, 120 overlap, never crossing a page or slide
       → embed with all-MiniLM-L6-v2 → store in ChromaDB with
         {doc_id, file_name, file_type, page_or_slide, unit, session_id, chunk_index}
       → status "Ready"   (or "Failed" with a clear reason)
```

Citation units:

| File type | Unit | Example |
|---|---|---|
| PDF | `Page` (one per PDF page) | `cn_notes.pdf, Page 4` |
| PPTX | `Slide` (text boxes, tables and speaker notes) | `DBMS_Unit2.pptx, Slide 7` |
| DOCX | `Page` (explicit page breaks start a new page) | `unit3.docx, Page 2` |
| TXT | `Part` (paragraphs grouped into ~1500-character parts) | `dbms.txt, Part 1` |

Scanned PDFs and handwritten notes (images) are **not** read — there is no OCR. Old `.ppt` and `.doc` files are rejected with a hint to save them as `.pptx` / `.docx` first.

---

## Project structure

```
RAG Study Assistant/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, security headers, startup cleanup + warm-up, friendly error handlers
│   │   ├── config.py            # all settings from backend/.env
│   │   ├── db.py                # SQLite (WAL) tables + document / message helpers
│   │   ├── deps.py              # X-Session-Id validation
│   │   ├── schemas.py           # request/response models
│   │   ├── rate_limit.py        # small in-memory rate limiter (per session and per address)
│   │   ├── routes/
│   │   │   ├── chat.py          # POST /api/chat (SSE), GET/DELETE /api/chat/history
│   │   │   └── documents.py     # POST/GET /api/documents, DELETE /api/documents/{id}
│   │   └── services/
│   │       ├── extract.py       # PDF / PPTX / DOCX / TXT → pages of text
│   │       ├── chunk.py         # ~800-char chunks, 120 overlap, per page
│   │       ├── embeddings.py    # all-MiniLM-L6-v2 (lazy loaded)
│   │       ├── vectorstore.py   # ChromaDB add / search / delete (filtered by session)
│   │       ├── ingest.py        # extract → chunk → embed → store pipeline
│   │       ├── retrieve.py      # top-5 search, threshold, citations, prompt context
│   │       └── llm.py           # Groq model, prompts, follow-up rewriting, friendly errors
│   ├── tests/                   # pytest suite (no network, no API key needed)
│   ├── data/                    # created at runtime: app.db, chroma/   (git-ignored)
│   ├── storage/                 # created at runtime: uploads/<session>/ (git-ignored)
│   ├── check_models.py          # lists Groq chat models your key can use
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── pages/               # Landing.tsx, Chat.tsx
│   │   ├── components/          # ChatWindow, MessageBubble, CodeBlock, CopyButton, UploadPanel,
│   │   │                        # FileList, SourceBadge, ConfirmDialog, ErrorBoundary
│   │   ├── hooks/useMediaQuery.ts
│   │   ├── api/client.ts        # typed fetch/XHR/SSE client
│   │   ├── lib/                 # session id, clipboard helper, text helpers, lazy page loader
│   │   ├── types.ts
│   │   ├── App.tsx              # routes: "/" landing, "/chat" assistant (chat page is lazy-loaded)
│   │   ├── main.tsx
│   │   └── index.css            # Tailwind + Markdown/code styles
│   ├── vite.config.ts           # dev/preview proxy: /api → http://127.0.0.1:8000
│   ├── index.html               # title, description, favicon, social meta tags
│   └── package.json
├── PRD.md
└── README.md
```

---

## Requirements

- Windows 10/11 (commands below are for PowerShell and Command Prompt)
- **Python 3.12** (the backend venv uses 3.12 because some ML libraries are not ready for 3.15 yet)
- **Node.js 20+** (tested with Node 26)
- A free **Groq API key** from <https://console.groq.com/keys>
- Internet access the first time: to download Python/npm packages and the embedding model (~90 MB, cached afterwards)

---

## 1. Backend setup

Run from the project root (`RAG Study Assistant`).

**PowerShell:**

```powershell
# 1. Create the virtual environment with Python 3.12
py -3.12 -m venv backend\.venv

# 2. Activate it (your prompt now starts with (.venv))
backend\.venv\Scripts\Activate.ps1

# If PowerShell blocks scripts, run this once and try again:
# Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# 3. Install dependencies (PyTorch etc. are large — the first install can take several minutes)
pip install -r backend\requirements.txt

# 4. Create your .env file and add your Groq API key
Copy-Item backend\.env.example backend\.env
notepad backend\.env
```

**Command Prompt:**

```bat
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\activate.bat
pip install -r backend\requirements.txt
copy backend\.env.example backend\.env
notepad backend\.env
```

Your `backend\.env` minimally needs:

```env
GROQ_API_KEY=gsk_your_real_key_here
GROQ_MODEL=openai/gpt-oss-120b
```

All other settings have sensible defaults (see [Configuration](#configuration)); every one is documented in `backend/.env.example`.

### Run the backend

**PowerShell** (prompt starts with `PS`):

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --port 8000
```

**Command Prompt** (prompt starts with `C:\...>`):

```bat
cd backend
.venv\Scripts\activate.bat
python -m uvicorn app.main:app --reload --port 8000
```

**No activation needed** (works in both shells):

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

> Activate the virtual environment **every time you open a new terminal** — the prompt then shows `(.venv)`.
> If you skip activation, `python` comes from your global Python and fails with `ModuleNotFoundError: No module named 'fastapi'`.
> In **PowerShell** use `Activate.ps1`; `activate.bat` runs in a separate cmd process and leaves your PowerShell on the global Python. In **cmd** use `activate.bat`.
> Check with `python -c "import sys; print(sys.executable)"` — it must point inside `backend\.venv`.

- API docs (interactive): <http://localhost:8000/docs>
- Health check: <http://localhost:8000/api/health>

**Startup takes about 20–30 seconds before the server answers its first request.** During that time it loads the local embedding model (about 90 MB, downloaded from Hugging Face only on the very first run) and prepares the Groq clients, so that the first upload and the first question do not wait for them. Watch for `Application startup complete.` in the terminal (or open `/api/health`), and use `--reload` only while developing: every code change restarts this warm-up.

---

## 2. Frontend setup and run

Open a **second** terminal in the project root (keep the backend running):

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite dev server forwards every `/api` request to `http://127.0.0.1:8000`, so the browser only talks to one origin.

Production-style preview:

```powershell
cd frontend
npm run build          # type-check + minified build into frontend/dist
npm run preview        # http://localhost:4173 (also proxies /api → 127.0.0.1:8000)
npm run lint           # oxlint
```

The build splits the bundle: the landing page loads first, and the chat page (Markdown renderer, syntax highlighting) is downloaded on demand when you click **Start Studying** (hovering the button starts the download early). If the API is served from a different origin than the page, set `VITE_API_BASE_URL` at build time (for example `VITE_API_BASE_URL=https://api.example.com/api npm run build`) and add the page's origin to `CORS_ORIGINS` in `backend/.env`.

### Using the app

1. The **landing page** introduces the assistant and its three features (Ask, Upload, Cited answers). Click **Start Studying**.
2. In the chat page, drag & drop or choose your notes in the **Upload notes** panel on the left. Each file shows *Uploading → Processing → Ready* (or *Failed* with the reason). Allowed: PDF, PPTX, DOCX, TXT, up to 20 MB each.
3. Ask a question. The answer streams in with Markdown and code blocks; source chips such as `DBMS_Unit2.pptx, Slide 7` appear under answers that used your notes.
4. Ask a follow-up (e.g. "give me an example of that"). The chat remembers the last 6 messages.
5. Ask something not in your notes: the answer starts with **"This isn't in your notes."** and continues as a general answer with no sources.
6. Delete a file with the trash icon and confirm inline — its vectors and saved copy are removed too. **New Chat** asks for confirmation, then clears the conversation but keeps your files.
7. On a phone-sized screen the notes panel opens with the **Notes** button (close it with the X button, the Escape key, or by tapping outside it).
8. Answers can be copied with the **Copy** button, and code blocks have their own copy button. A **Jump to latest** button appears when you scroll up during a long chat. While an answer is streaming you can press ■ to stop it; the partial reply stays visible and is not saved to history.

---

## Configuration (`backend/.env`)

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_API_KEY` | — | **Required.** Your Groq API key. Stored only in `backend/.env` (never sent to the browser). |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq chat model that writes the answers. Run `python check_models.py` to list models your key can use. |
| `GROQ_REWRITE_MODEL` | `openai/gpt-oss-20b` | Small, fast model used only to rewrite follow-up questions. It has its own Groq request and token budget, so follow-ups do not spend the answer model's quota. If your key cannot use it, set it to the same value as `GROQ_MODEL`. |
| `DATABASE_PATH` | `data/app.db` | SQLite file (relative to `backend/`). |
| `CHROMA_PATH` | `data/chroma` | ChromaDB folder (relative to `backend/`). |
| `STORAGE_PATH` | `storage` | Folder for saved uploads (`storage/uploads/<session>/<doc_id>.<ext>`). |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173` | Browser origins allowed to call the API directly (not needed when using the Vite proxy). `5173` = dev server, `4173` = preview server. |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Local embedding model. |
| `CHUNK_SIZE` | `800` | Characters per chunk. |
| `CHUNK_OVERLAP` | `120` | Characters repeated between neighbouring chunks. |
| `RETRIEVAL_TOP_K` | `5` | Chunks fetched per question. |
| `SIMILARITY_THRESHOLD` | `0.27` | Minimum cosine similarity (0–1) for a chunk to be used. |
| `MAX_FILE_SIZE_MB` | `20` | Upload size limit. |
| `HISTORY_MESSAGE_LIMIT` | `6` | Previous messages sent as follow-up context. |
| `CHAT_RATE_LIMIT_PER_MINUTE` | `20` | Chat requests per minute per session (`0` disables). |
| `UPLOAD_RATE_LIMIT_PER_MINUTE` | `10` | Upload requests per minute per session (`0` disables). |
| `CHAT_IP_RATE_LIMIT_PER_MINUTE` | `60` | Chat requests per minute per client address, across all sessions (`0` disables). Session ids come from the browser, so this is the backstop against someone inventing new ids to flood the Groq key. |
| `UPLOAD_IP_RATE_LIMIT_PER_MINUTE` | `30` | Upload requests per minute per client address, across all sessions (`0` disables). |

These limits are counted in memory and reset when the backend restarts. Old counters are pruned automatically, so memory stays bounded. If the backend runs behind a reverse proxy, every request appears to come from the proxy's address — raise the per-address limits, or turn them off with `0` and enforce limits at the proxy.

Optional tuning lines are commented out in `backend/.env.example`; uncomment and edit to override a default, then restart the backend.
If `GROQ_MODEL` contains a `gpt-oss` model, the backend automatically sends `reasoning_effort="low"` so the first words arrive quickly.

---

## API reference

Every endpoint except `/api/health` requires `X-Session-Id` (1–100 characters: letters, digits, `-`, `_`). Missing/invalid header → `400`.

| Method | Endpoint | Purpose | Success |
|---|---|---|---|
| `POST` | `/api/documents` | Upload and process one file (`multipart/form-data`, field `file`) | `201` with the document (`status: "Ready"`) |
| `GET` | `/api/documents` | List this session's files (newest first) | `200` list |
| `DELETE` | `/api/documents/{id}` | Delete a file, its vectors and its saved copy | `200 {"deleted": id}` |
| `POST` | `/api/chat` | Ask a question; streams the reply as Server-Sent Events | `200 text/event-stream` |
| `GET` | `/api/chat/history` | Get this session's messages, oldest first | `200` list |
| `DELETE` | `/api/chat/history` | Clear the chat (files are kept) | `200 {"deleted": n}` |
| `GET` | `/api/health` | Health check (no session header needed) | `200 {"status": "ok"}` |

Document shape: `{"id", "file_name", "file_type", "status", "created_at"}` where `status` is `Processing`, `Ready` or `Failed`.
Message shape: `{"id", "role", "content", "sources": [...], "created_at"}` where each source is
`{"doc_id", "file_name", "page_or_slide", "unit", "label"}`.

### Chat stream events (`POST /api/chat`, body `{"message": "..."}`, 1–4000 characters)

| Event | Meaning |
|---|---|
| `data: {"type": "token", "content": "..."}` | A piece of the answer (append to the previous pieces) |
| `data: {"type": "done", "sources": [...]}` | The answer finished; `sources` lists the citations used (`[]` for general answers) |
| `data: {"type": "error", "message": "..."}` | Something failed after streaming started (the frontend shows a Retry button) |

### Error responses

| Status | When | Body |
|---|---|---|
| `400` | Unsupported type, empty file, old `.ppt`/`.doc`, missing/invalid `X-Session-Id` | `{"detail": "clear message"}` |
| `409` | Same file content already uploaded in this session | `{"detail": "You already uploaded '...'"}` |
| `413` | File larger than 20 MB (a request whose `Content-Length` is far over the limit is rejected before the body is read) | `{"detail": "'...' is too large..."}` |
| `422` | Invalid request body (for example a missing, blank or over-4000-character message, a missing `file` field, malformed JSON) | `{"detail": "clear message"}` |
| `422` | File saved but could not be processed (corrupt, no readable text, scanned PDF...) | `{"detail": {"message": "...", "document": {..., "status": "Failed"}}}` |
| `429` | Rate limit exceeded (chat or upload, per session or per client address) | `{"detail": "Too many requests..."}` + `Retry-After` header |
| `500` | Unexpected server error (details are logged, not shown) | `{"detail": "Something went wrong on the server. Please try again."}` |
| `503` | Groq not configured, retrieval failure, vector delete failure, temporary storage problem | `{"detail": "clear message"}` |

Every response also carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and a restrictive `Permissions-Policy`. Upload file names are cleaned before saving: folder paths, control characters and invisible direction marks are removed, and names longer than 180 characters are shortened (keeping the extension). A plain `.txt` file that really contains binary data (for example a renamed `.docx` or `.exe`) is rejected with a clear message instead of being indexed as garbage. If the server stops while a file is `Processing`, the next start marks it `Failed` and removes its partial vectors and saved copy.

The chat history is written only when an answer finishes: the question, the answer and its citations are saved together in one transaction. If the model fails *while* streaming, the failure arrives as an `error` SSE event instead (the HTTP status is already 200 at that point). If the student presses **Stop** or closes the browser before the reply finishes, nothing is saved (the frontend keeps the partial text visible until the page is reloaded). History therefore only ever contains complete question + answer pairs — clicking **Retry** sends the question again cleanly, and a question whose answer was stopped or failed never shows up as an orphan on the next page load.

### Try the API without the frontend (PowerShell, second window)

```powershell
# Health check
Invoke-RestMethod http://localhost:8000/api/health

# Upload a TXT file
curl.exe -s -X POST http://localhost:8000/api/documents `
  -H "X-Session-Id: test-session-1" `
  -F "file=@C:\path\to\notes.txt"

# List files
Invoke-RestMethod http://localhost:8000/api/documents -Headers @{ "X-Session-Id" = "test-session-1" }

# Ask a question (streamed reply)
curl.exe -N -X POST http://localhost:8000/api/chat `
  -H "Content-Type: application/json" `
  -H "X-Session-Id: test-session-1" `
  -d '{\"message\": \"What is second normal form?\"}'

# Read / clear chat history
Invoke-RestMethod http://localhost:8000/api/chat/history -Headers @{ "X-Session-Id" = "test-session-1" }
Invoke-RestMethod -Method Delete http://localhost:8000/api/chat/history -Headers @{ "X-Session-Id" = "test-session-1" }

# Delete a file (use the id from the list)
curl.exe -s -X DELETE http://localhost:8000/api/documents/1 -H "X-Session-Id: test-session-1"
```

A streamed chat reply looks like this:

```
data: {"type": "token", "content": "Second normal form"}
data: {"type": "token", "content": " removes partial dependencies (dbms.txt, Part 1)."}
data: {"type": "done", "sources": [{"doc_id": 1, "file_name": "dbms.txt", "page_or_slide": 1, "unit": "Part", "label": "dbms.txt, Part 1"}]}
```

---

## Tests

The backend has an automated test suite (pytest) covering extraction, chunking, uploads/validation, file-name cleaning, deletion, chat streaming (including cancelled/empty replies), citations, the "not in your notes" fallback, follow-up rewriting, history, friendly errors and rate limits. It uses fake embeddings and a fake LLM, so it needs **no API key, no internet and no model download**.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pytest -q
```

```bat
cd backend
.venv\Scripts\activate.bat
python -m pytest -q
```

Frontend type-check + production build:

```powershell
cd frontend
npm run build
```

---

## Tuning retrieval (`SIMILARITY_THRESHOLD`)

The threshold decides when notes count as "relevant". The default is `0.27` cosine similarity with `all-MiniLM-L6-v2`, measured on sample notes (DBMS slides, OS notes, networking notes, a PDF):

| Threshold | Answerable questions that found their notes | Unrelated questions that still grabbed a weak excerpt |
|---|---|---|
| `0.35` | 39 / 56 | 0 / 40 |
| `0.27` (default) | 47 / 56 | 4 / 40 |
| `0.25` | 50 / 56 | 7 / 40 |

Clearly unrelated questions usually score below `0.2` ("Who won the 1998 World Cup?" → `0.07`, "How do I bake a chocolate cake?" → `0.03`), while short real questions can score just under `0.3` ("How does a switch work?" → `0.28`, "What is segmentation?" → `0.28`). A weak excerpt is not harmful: the LLM is instructed to answer "This isn't in your notes." when the excerpts do not contain the answer, and the reply then reports no sources.

- **Answers from notes missing / too many "This isn't in your notes." replies** → lower it (e.g. `0.24`).
- **Unrelated questions use up your Groq tokens** (weak excerpts are sent and the model rejects them) → raise it (e.g. `0.32`).

How to tune with your own files: upload your notes, ask ~10 questions whose answers are in them and ~5 that are not, and watch the `sources` list in the `done` event (or the chips in the UI). Pick the threshold that keeps answerable questions cited and unanswerable ones uncited, then set `SIMILARITY_THRESHOLD` in `backend/.env` and restart the backend.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'fastapi'` | The virtual environment is not active. Activate it (`.\.venv\Scripts\Activate.ps1` in PowerShell, `.venv\Scripts\activate.bat` in cmd) or run `.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000`. |
| `... cannot be loaded because running scripts is disabled` | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use the activation-free command above. |
| Chat shows "GROQ_API_KEY is missing..." | Add your key to `backend/.env` and restart the backend. |
| `Groq could not find the model '...' (HTTP 404)` | Groq retired or renamed that model. Run `python check_models.py` in `backend/` and set `GROQ_MODEL` in `backend/.env` to a listed model (e.g. `openai/gpt-oss-120b`), then restart. |
| "Can't reach the server..." in the browser | The backend is not running on port 8000, or the frontend was opened without the Vite proxy. Start `uvicorn` from `backend/` and open <http://localhost:5173>. |
| "Could not reach the Groq API" | Check your internet connection and try again. |
| "Groq's rate limit was reached (the free tier allows about 8,000 tokens per minute per model)" | You asked several questions within one minute. The app does not hide this behind a long wait: the answer shows this message with a **Retry** button. Wait a few seconds and click Retry. Answers are kept concise and old history is shortened so questions use as few tokens as possible. |
| "Groq's daily free-tier request limit for this model is used up. It resets in about ..." (or "daily free-tier token limit" when the daily token quota runs out first) | Groq's free tier allows about **100 requests and 200,000 tokens per model per day** (on top of the tokens-per-minute limit), so a full day of studying can use it up. The message tells you when it resets. To keep going now, set `GROQ_MODEL` (and `GROQ_REWRITE_MODEL`) in `backend/.env` to another model your key can use (`python check_models.py` lists them; for example `qwen/qwen3.8-27b` or `openai/gpt-oss-20b`) and restart the backend, or upgrade the Groq plan. Follow-up rewriting already uses its own model (`GROQ_REWRITE_MODEL`) so it does not spend the answer model's requests. |
| First upload is slow | The embedding model is loading/downloading (once, ~90 MB from Hugging Face). Later uploads are faster. If Hugging Face is blocked, the first model download cannot complete — try again on an open network. |
| "This conversation is too long for the AI model. Click New Chat and ask again." | The conversation outgrew the model's context window. Click **New Chat** (your files are kept) and ask again. |
| "This PDF is password-protected" | Remove the password, save again and upload the unlocked copy. |
| "This file does not look like plain text..." | A `.txt` upload contains binary data (for example a renamed Word file or program). Upload the original PDF/PPTX/DOCX, or save the text as a real UTF-8 `.txt` file. |
| "No readable text was found..." | The file is empty, a scanned image PDF, or only has content in images. OCR is not supported; upload a text-based version. |
| `.ppt` / `.doc` rejected | Open the file in PowerPoint/Word and save it as `.pptx` / `.docx`. |
| "You already uploaded '...'" | The same file content is already in this session. Delete the existing file first if you want to upload it again. |
| Upload shows **Failed** | Hover/read the message next to the file, delete the failed row and try again. A file left "Processing" when the server was stopped is marked Failed on the next start. |
| Port 8000 already in use | Stop the old backend (close its terminal, or `Get-NetTCPConnection -LocalPort 8000` then `Stop-Process -Id <pid>`), or run on another port and update `frontend/vite.config.ts`. |
| "Could not open the vector database" | Make sure `backend/data/` is writable. To reset everything, stop the backend and delete `backend/data/` and `backend/storage/` (all chats and files are removed). |

---

## Privacy and limitations

- **No accounts.** Files and chats are tied to a random id in this browser's `localStorage`. Clearing site data or using another browser starts a fresh session; anyone with the same session id could access that data (it is not real authentication).
- **Third-party AI.** To answer your question, the retrieved excerpts from your notes (top 5 chunks) and the recent chat history are sent to **Groq**. Do not upload material you are not allowed to share with a third-party API.
- **Local storage.** Uploaded files, the SQLite database and ChromaDB vectors stay on the machine running the backend (`backend/data/`, `backend/storage/`). Deleting a file removes its row, its vectors and its saved copy.
- **No OCR / handwriting.** Only text that can be extracted from the file is used. Speaker notes in PPTX files and tables are included.
- **Word page numbers** come from explicit page breaks in the DOCX. Words added without page breaks are treated as one page (or the page breaks Word recorded while saving).
- **Answers can still be imperfect.** The prompts require citing only provided excerpts and saying "This isn't in your notes." otherwise, but always check important facts against your source.
- **In-memory rate limits** reset when the backend restarts.
