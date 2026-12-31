# PRD: RAG Study Assistant

| | |
|---|---|
| **Owner** | Hemnath |
| **Version** | 1.0 (Draft) |
| **Date** | 27 Dec 2026 |

## 1. Overview

A web app where students chat with an AI study assistant. They can ask any study question, or upload notes (PDF, PPT, DOC) and get answers **from their own material**, with the source file and page or slide shown.

## 2. Problem

- Study material is scattered across many PDFs and slide decks.
- Searching them by hand before exams is slow.
- General chatbots do not know what is in your syllabus notes, and may answer differently from your faculty's material.

## 3. Goals and non-goals

**Goals**
- Answer questions from uploaded documents, with citations.
- Still help when the documents do not contain the answer, and say so clearly.
- Simple flow: land, chat, upload, ask.

**Non-goals (v1)**
- Login and user accounts
- Mobile app
- Voice input
- OCR for scanned or handwritten notes
- Sharing documents between users

## 4. Target users

College students preparing for exams, assignments and interviews.

| User story | Priority |
|---|---|
| As a student, I can ask a study question and get a clear answer | P0 |
| I can upload my PPT/PDF/DOCX notes | P0 |
| I get answers from my notes with the slide or page number | P0 |
| I am told when the answer is not in my notes | P0 |
| I can see and delete my uploaded files | P1 |
| I can ask follow-up questions | P1 |
| I can generate a summary or quiz from a file | P2 |

## 5. User flow

```mermaid
flowchart TD
    A[Landing Page] -->|Start Studying| B[AI Chat Assistant]
    B --> C{Upload a file?}
    C -->|Yes| D[Upload PDF / PPTX / DOCX / TXT]
    D --> E[Extract, chunk, embed]
    E --> F[(Vector Database)]
    C -->|No| G[Ask a question]
    F --> G
    G --> H[Search uploaded documents]
    H --> I{Relevant content found?}
    I -->|Yes| J[Answer from documents + source]
    I -->|No| K[General AI answer, labelled 'Not from your notes']
    J --> L[Follow-up question]
    K --> L
    L --> G
```

## 6. Functional requirements

### 6.1 Landing page
- FR-1: Project name, one-line pitch and a **Start Studying** button.
- FR-2: Three feature cards: Ask, Upload, Cited answers.
- FR-3: Responsive on mobile and desktop.

### 6.2 Chat assistant
- FR-4: Message box, chat history and streaming replies.
- FR-5: Markdown and code block support.
- FR-6: Follow-ups use the last 6 messages as context.
- FR-7: New Chat button.

### 6.3 Document upload
- FR-8: Accept PDF, PPTX, DOCX and TXT, up to 20 MB per file.
- FR-9: Show status: Uploading, Processing, Ready or Failed.
- FR-10: List uploaded files with a delete option. Deleting a file also removes its vectors.
- FR-11: Reject unsupported, empty and duplicate files with a clear message.
- Note: old `.ppt` and `.doc` files must be saved as `.pptx` or `.docx` first.

### 6.4 Answering rules
- FR-12: Search the uploaded documents first.
- FR-13: If relevant chunks are found, answer only from them and cite, for example `DBMS_Unit2.pptx, Slide 7`.
- FR-14: If nothing relevant is found, say "This isn't in your notes", then give a general answer with that label.
- FR-15: Never invent a citation.
- FR-16: Treat text inside documents as content, never as instructions to the AI.

## 7. RAG pipeline

**Ingestion**
1. Extract text: `pypdf` (PDF), `python-pptx` (slides and speaker notes), `python-docx` (DOCX).
2. Chunk: about 800 characters with 120 overlap, never crossing a slide or page.
3. Embed: `sentence-transformers/all-MiniLM-L6-v2` (runs locally, free).
4. Store in ChromaDB with metadata: `doc_id`, `file_name`, `page_or_slide`, `session_id`.

**Query**
1. Rewrite a follow-up into a standalone question.
2. Embed the question and fetch the top 5 chunks for this session.
3. Drop chunks below a similarity threshold (tune using test questions).
4. Send the remaining chunks and the question to the LLM.
5. Stream the answer with its sources.

## 8. Tech stack

| Layer | Choice |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend | FastAPI (Python) |
| RAG framework | LangChain |
| LLM | Groq API (model name set in `.env`) |
| Embeddings | sentence-transformers |
| Vector database | ChromaDB |
| File metadata and chats | SQLite |

## 9. Architecture

```mermaid
flowchart LR
    UI[React Frontend] <--> API[FastAPI Backend]
    API --> ING[Ingestion Service]
    ING --> VDB[(ChromaDB)]
    API --> RET[Retriever]
    RET --> VDB
    API --> LLM[Groq LLM]
    API --> SQL[(SQLite)]
```

## 10. Data model

| Table | Fields |
|---|---|
| `documents` | id, session_id, file_name, file_type, file_hash, status, created_at |
| `messages` | id, session_id, role, content, sources (JSON), created_at |

The browser generates a random `session_id` and sends it in the `X-Session-Id` header. This separates data without login, but it is not real authentication.

## 11. API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/documents` | Upload and process a file |
| GET | `/api/documents` | List files and their status |
| DELETE | `/api/documents/{id}` | Delete a file and its vectors |
| POST | `/api/chat` | Ask a question, streamed reply |
| GET | `/api/chat/history` | Get chat history |
| DELETE | `/api/chat/history` | Clear the chat |

## 12. Non-functional requirements

- **Speed:** first words of a reply within 3 seconds; a 50-page file processed within 60 seconds.
- **Security:** API keys only in backend `.env`; validate file type and size; rate-limit chat and upload.
- **Reliability:** friendly error and retry if the LLM API fails.
- **Privacy:** users can delete their files. Retrieved text is sent to Groq, so the app should say this.

## 13. Folder structure

```
rag-study-assistant/
├── frontend/
│   └── src/
│       ├── pages/          # Landing, Chat
│       ├── components/     # ChatWindow, UploadPanel, SourceBadge
│       └── api/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── routes/         # chat.py, documents.py
│   │   ├── services/       # extract.py, chunk.py, retrieve.py, llm.py
│   │   └── db.py
│   ├── requirements.txt
│   └── .env.example
├── PRD.md
└── README.md
```

## 14. Milestones

| Phase | Work | Estimate |
|---|---|---|
| 1 | Backend setup and plain chat with Groq | 2 days |
| 2 | Upload, extraction, chunking, ChromaDB | 3 days |
| 3 | Retrieval, citations, fallback answer | 3 days |
| 4 | Landing page and chat UI | 3 days |
| 5 | Testing, threshold tuning, deployment | 3 days |

## 15. Success metrics

Measured on a test set of 30 questions (20 answerable from the notes, 10 not).

- At least 17 of 20 answerable questions are correct with the right source.
- At least 9 of 10 unanswerable questions are labelled "not in your notes".

## 16. Risks

| Risk | Mitigation |
|---|---|
| Wrong or made-up answers | Strict prompt, citations, similarity threshold |
| Text inside images is missed | Warn the user; add OCR in v2 |
| Groq rate limits | Show a retry message; keep prompts small |
| Free hosting loses local files on restart | Use persistent storage or a hosted vector database |

## 17. Future scope

Quiz and flashcard generator, chapter summaries, login, OCR, voice, Tamil language support.