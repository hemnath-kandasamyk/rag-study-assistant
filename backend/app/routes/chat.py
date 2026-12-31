"""Chat endpoints: ask a question (streamed, with citations), read history, clear history."""

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_core.messages import BaseMessage

from .. import db
from ..config import get_settings
from ..deps import get_session_id
from ..rate_limit import check_rate_limit, client_ip
from ..schemas import ChatRequest, MessageOut
from ..services import llm as llm_service
from ..services import retrieve as retrieve_service

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _sse(event: dict) -> str:
    """Format one Server-Sent Event line (the frontend reads these as the reply streams)."""
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


async def answer_events(
    llm,
    messages: list[BaseMessage],
    sources: list[dict],
    session_id: str,
    question: str,
) -> AsyncIterator[str]:
    """
    Stream one answer as SSE events, then save the question + answer + citations together.

    Nothing is written to the chat history until the answer has finished. If the model
    fails, returns an empty reply, or the browser disconnects / the student presses Stop
    mid-answer, nothing is saved, so history only ever holds complete question + answer
    pairs and Retry starts cleanly. (Cleaning up after a half-saved question would depend
    on the server noticing the disconnect while the reply is still being generated, which
    is not guaranteed to happen before the next request reads the history.)
    """
    answer_parts: list[str] = []
    try:
        async for token in llm_service.stream_answer(llm, messages):
            answer_parts.append(token)
            yield _sse({"type": "token", "content": token})
    except Exception as exc:
        # Headers are already sent, so report the failure inside the stream
        yield _sse({"type": "error", "message": llm_service.friendly_error(exc)})
        return

    answer = "".join(answer_parts)
    if not answer.strip():
        yield _sse({"type": "error", "message": "The AI did not return an answer. Please try again."})
        return

    # A general answer ("This isn't in your notes. ...") cites nothing, even if some
    # weakly related excerpts were passed to the model and it chose not to use them.
    answer_sources = [] if llm_service.says_not_in_notes(answer) else sources
    # Save the complete exchange in one transaction, then tell the browser it is done
    db.add_exchange(session_id, question, answer, answer_sources)
    yield _sse({"type": "done", "sources": answer_sources})


@router.post("")
async def ask_question(
    payload: ChatRequest,
    request: Request,
    session_id: str = Depends(get_session_id),
) -> StreamingResponse:
    """
    Answer a question and stream the reply as Server-Sent Events:

      data: {"type": "token", "content": "..."}   one piece of the answer
      data: {"type": "done", "sources": [...]}    the answer finished + citations used
      data: {"type": "error", "message": "..."}   something failed while answering
    """
    settings = get_settings()

    # Basic protection against flooding the chat endpoint (HTTP 429 when exceeded).
    # The per-address limit backs up the per-session one (session ids come from the browser).
    check_rate_limit("chat-ip", client_ip(request), settings.chat_ip_rate_limit_per_minute)
    check_rate_limit("chat", session_id, settings.chat_rate_limit_per_minute)

    # Create the LLM first so a configuration problem returns a clear HTTP error
    try:
        llm = llm_service.get_llm()
    except llm_service.LLMConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    question = payload.message

    # Load the last 6 messages BEFORE saving the new question (FR-6: follow-up context)
    history = [
        {"role": row["role"], "content": row["content"]}
        for row in db.get_recent_messages(session_id, settings.history_message_limit)
    ]

    # --- RAG step 1 + 2: search the notes, then build citations + prompt ---
    # Nothing is saved to the history yet: see answer_events().
    try:
        chunks: list[retrieve_service.RetrievedChunk] = []
        if db.count_documents(session_id, status="Ready") > 0:
            # 1a. Rewrite a follow-up ("explain it again") into a standalone search question
            search_question = question
            if history:
                rewrite_llm = llm_service.get_rewrite_llm()
                search_question = await llm_service.rewrite_question(rewrite_llm, question, history)

            # 1b-1d. Embed the question, fetch top 5 chunks, drop weak matches
            chunks = await retrieve_service.retrieve_chunks(session_id, search_question)

        sources = retrieve_service.unique_sources(chunks)  # e.g. [{"label": "DBMS_Unit2.pptx, Slide 7", ...}]
        context = retrieve_service.build_context(chunks)  # "" when nothing relevant was found
        messages = llm_service.build_messages(question, history, context)
    except (retrieve_service.RetrievalError, llm_service.LLMConfigError) as exc:
        # Return a normal HTTP error: the frontend shows it with a Retry button
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    # --- RAG step 3: stream the answer, then save question + answer together ---
    return StreamingResponse(
        answer_events(llm, messages, sources, session_id, question),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/history", response_model=list[MessageOut])
def get_history(session_id: str = Depends(get_session_id)) -> list[dict]:
    """Return this session's chat messages, oldest first."""
    return db.get_messages(session_id)


@router.delete("/history")
def clear_history(session_id: str = Depends(get_session_id)) -> dict:
    """Delete this session's chat messages (uploaded files are kept)."""
    deleted = db.clear_messages(session_id)
    return {"deleted": deleted}
