"""API tests for chat (streaming SSE answers, citations, fallback), history and rate limits."""

import pytest

from conftest import (
    DBMS_NOTES,
    OS_NOTES,
    answer_text,
    headers,
    parse_sse,
    upload_file,
    upload_text,
)

from app import db
from app.config import get_settings
from app.services import llm as llm_service
from app.services import retrieve as retrieve_service


def ask(client, session_id: str, message: str):
    """POST /api/chat and return the raw response."""
    return client.post("/api/chat", headers=headers(session_id), json={"message": message})


def ask_ok(client, session_id: str, message: str) -> list[dict]:
    """POST /api/chat, check it streamed fine and return the parsed SSE events."""
    response = ask(client, session_id, message)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    assert events and events[-1]["type"] == "done", events
    return events


def system_texts(messages) -> list[str]:
    """The contents of all system messages sent to the LLM."""
    from langchain_core.messages import SystemMessage

    return [message.content for message in messages if isinstance(message, SystemMessage)]


# ---------------------------------------------------------------------------
# Answers without notes (FR-14)
# ---------------------------------------------------------------------------


def test_chat_without_documents_gives_labelled_general_answer(client, session_id, fake_llm):
    events = ask_ok(client, session_id, "  What is an operating system?  ")

    # Streamed tokens join into the full answer; no citations were used
    assert answer_text(events) == fake_llm.reply
    assert events[-1]["sources"] == []
    assert all(event["type"] == "token" for event in events[:-1])

    # The prompt asked for the \"not in your notes\" rule and sent no excerpts
    sent = fake_llm.stream_calls[0]
    systems = system_texts(sent)
    assert llm_service.NO_NOTES_RULE in systems
    assert not any("Notes excerpts" in text for text in systems)
    assert sent[-1].content == "What is an operating system?"  # whitespace trimmed

    # Both messages are saved and returned by the history endpoint
    history = client.get("/api/chat/history", headers=headers(session_id)).json()
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == "What is an operating system?"
    assert history[1]["content"] == fake_llm.reply
    assert history[1]["sources"] == []


def test_chat_with_only_failed_documents_uses_general_answer(client, session_id, fake_llm):
    failed = upload_file(client, session_id, "broken.pdf", b"not a pdf")
    assert failed.status_code == 422

    events = ask_ok(client, session_id, "What is an operating system?")

    assert events[-1]["sources"] == []
    assert llm_service.NO_NOTES_RULE in system_texts(fake_llm.stream_calls[0])


# ---------------------------------------------------------------------------
# Answers from the uploaded notes, with citations (FR-13, FR-15, FR-16)
# ---------------------------------------------------------------------------


def test_question_answered_from_notes_returns_citations(client, session_id, make_fake_llm):
    doc = upload_text(client, session_id, "dbms.txt", DBMS_NOTES).json()
    reply = "Second normal form removes partial dependencies (dbms.txt, Part 1)."
    fake_llm = make_fake_llm(reply=reply)

    events = ask_ok(client, session_id, "What does second normal form remove?")

    assert answer_text(events) == reply
    expected_source = {
        "doc_id": doc["id"],
        "file_name": "dbms.txt",
        "page_or_slide": 1,
        "unit": "Part",
        "label": "dbms.txt, Part 1",
    }
    assert events[-1]["sources"] == [expected_source]

    # The prompt contained the citation rules and the retrieved excerpt, not the fallback rule
    systems = system_texts(fake_llm.stream_calls[0])
    assert llm_service.NOTES_RULES in systems
    assert llm_service.NO_NOTES_RULE not in systems
    assert any("Notes excerpts" in text and "[Excerpt 1 - Source: dbms.txt, Part 1]" in text for text in systems)
    assert any("Second normal form removes partial dependencies" in text for text in systems)

    # The saved assistant message keeps its sources for later page loads
    history = client.get("/api/chat/history", headers=headers(session_id)).json()
    assert history[-1]["role"] == "assistant"
    assert history[-1]["content"] == reply
    assert history[-1]["sources"] == [expected_source]


def test_unrelated_question_ignores_uploaded_notes(client, session_id, make_fake_llm):
    upload_text(client, session_id, "dbms.txt", DBMS_NOTES)
    fake_llm = make_fake_llm(reply="This isn't in your notes.\n\nFrance won the 1998 FIFA World Cup.")

    events = ask_ok(client, session_id, "Who won the 1998 World Cup?")

    assert answer_text(events).startswith("This isn't in your notes.")
    assert events[-1]["sources"] == []
    systems = system_texts(fake_llm.stream_calls[0])
    assert llm_service.NO_NOTES_RULE in systems
    assert not any("Notes excerpts" in text for text in systems)


def test_general_answer_clears_sources_even_when_excerpts_were_sent(client, session_id, make_fake_llm):
    # A weakly related excerpt can pass retrieval, yet the model decides the notes do not
    # answer the question. The reply then says "This isn't in your notes." and cites nothing.
    upload_text(client, session_id, "dbms.txt", DBMS_NOTES)
    fake_llm = make_fake_llm(reply="This isn't in your notes.\n\nA database table is a grid of rows and columns.")

    events = ask_ok(client, session_id, "What does second normal form remove in database tables?")

    # Excerpts were sent (so the model had a chance to use them) ...
    systems = system_texts(fake_llm.stream_calls[0])
    assert any("[Excerpt 1 - Source: dbms.txt, Part 1]" in text for text in systems)
    # ... but the completion is a general answer, so no source chips are reported or saved
    assert answer_text(events).startswith("This isn't in your notes.")
    assert events[-1]["sources"] == []
    history = client.get("/api/chat/history", headers=headers(session_id)).json()
    assert history[-1]["role"] == "assistant"
    assert history[-1]["sources"] == []


def test_sources_are_unique_per_file_and_page(client, session_id, make_fake_llm):
    # Long notes become several chunks and two "Part"s, so the same Part appears more than once
    paragraphs = [
        f"Paragraph {i}: database normalization organizes tables to reduce redundancy. "
        "Second normal form removes partial dependencies on a composite key. "
        "Third normal form removes transitive dependencies."
        for i in range(1, 13)
    ]
    upload_text(client, session_id, "dbms.txt", "\n\n".join(paragraphs))
    fake_llm = make_fake_llm(reply="Normalization organizes tables (dbms.txt, Part 1).")

    events = ask_ok(client, session_id, "second normal form partial dependencies composite key transitive")

    context_messages = [text for text in system_texts(fake_llm.stream_calls[0]) if "[Excerpt 1" in text]
    assert context_messages, "expected notes excerpts in the prompt"
    # More than one excerpt can come from the same page, but the citation list has no duplicates
    assert "[Excerpt 2" in context_messages[0]
    sources = events[-1]["sources"]
    labels = [source["label"] for source in sources]
    assert labels == sorted(set(labels), key=labels.index)  # unique, order kept
    assert "dbms.txt, Part 1" in labels
    assert "dbms.txt, Part 2" in labels


def test_notes_from_another_session_are_never_used(client, session_id, make_fake_llm):
    upload_text(client, session_id, "dbms.txt", DBMS_NOTES)
    fake_llm = make_fake_llm()

    events = ask_ok(client, "other-student", "What does second normal form remove?")

    assert events[-1]["sources"] == []
    assert llm_service.NO_NOTES_RULE in system_texts(fake_llm.stream_calls[0])


# ---------------------------------------------------------------------------
# Follow-up questions (FR-6)
# ---------------------------------------------------------------------------


def test_follow_up_is_rewritten_into_standalone_question(client, session_id, make_fake_llm):
    upload_text(client, session_id, "dbms.txt", DBMS_NOTES)
    fake_llm = make_fake_llm(
        reply="Second normal form removes partial dependencies (dbms.txt, Part 1).",
        rewrite="What does second normal form remove?",
    )

    # First question: nothing to rewrite yet
    ask_ok(client, session_id, "What does second normal form remove?")
    assert fake_llm.invoke_calls == []

    # Follow-up: "it" is replaced using the chat history, then the notes are searched
    events = ask_ok(client, session_id, "Explain it again with an example")

    assert len(fake_llm.invoke_calls) == 1
    rewrite_messages = fake_llm.invoke_calls[0]
    assert rewrite_messages[0].content == llm_service.REWRITE_PROMPT
    assert rewrite_messages[1].content == "What does second normal form remove?"
    assert rewrite_messages[2].content == fake_llm.reply
    assert "Explain it again with an example" in rewrite_messages[-1].content

    # Retrieval used the rewritten question, so the notes were found and cited
    assert [source["label"] for source in events[-1]["sources"]] == ["dbms.txt, Part 1"]
    # The human-readable prompt still shows the student's own follow-up + history
    assert fake_llm.stream_calls[1][-1].content == "Explain it again with an example"


def test_failed_rewrite_does_not_break_the_answer(client, session_id, monkeypatch):
    upload_text(client, session_id, "dbms.txt", DBMS_NOTES)

    class RewriteFailsLLM:
        def __init__(self):
            self.stream_calls = []

        async def astream(self, messages):
            from langchain_core.messages import AIMessageChunk

            self.stream_calls.append(messages)
            yield AIMessageChunk(content="Answer.")

        async def ainvoke(self, messages):
            raise RuntimeError("rewrite failed")

    fake = RewriteFailsLLM()
    monkeypatch.setattr(llm_service, "get_llm", lambda **kwargs: fake)

    ask_ok(client, session_id, "What is second normal form?")
    # The follow-up still works: the original question is used when rewriting fails
    events = ask_ok(client, session_id, "What is second normal form?")

    assert "Answer." in answer_text(events)


def test_only_last_six_messages_are_used_as_history(client, session_id, fake_llm):
    # Ten earlier messages: old question 0 ... old question 4 + answers
    for index in range(5):
        db.add_message(session_id, "user", f"old question {index}")
        db.add_message(session_id, "assistant", f"old answer {index}")

    ask_ok(client, session_id, "new question")

    sent = fake_llm.stream_calls[0]
    history_part = sent[2:-1]  # after the 2 system messages, before the new question
    assert [m.content for m in history_part] == [
        "old question 2",
        "old answer 2",
        "old question 3",
        "old answer 3",
        "old question 4",
        "old answer 4",
    ]
    assert sent[-1].content == "new question"


# ---------------------------------------------------------------------------
# Validation, errors and reliability
# ---------------------------------------------------------------------------


def test_missing_or_invalid_session_header_is_rejected(client):
    no_header = client.post("/api/chat", json={"message": "Hello"})
    assert no_header.status_code == 400
    assert no_header.json()["detail"] == "Missing X-Session-Id header."

    bad_header = client.post("/api/chat", headers={"X-Session-Id": "no spaces allowed"}, json={"message": "Hi"})
    assert bad_header.status_code == 400

    assert client.get("/api/chat/history").status_code == 400
    assert client.delete("/api/chat/history").status_code == 400


def test_blank_or_missing_message_is_rejected(client, session_id):
    for body in ({"message": ""}, {"message": "   \n  "}, {}, {"message": "x" * 4001}):
        response = client.post("/api/chat", headers=headers(session_id), json=body)
        assert response.status_code == 422, body

    assert client.get("/api/chat/history", headers=headers(session_id)).json() == []


def test_missing_api_key_returns_503_and_saves_nothing(client, session_id, monkeypatch):
    def broken_get_llm(**kwargs):
        raise llm_service.LLMConfigError("GROQ_API_KEY is missing. Add it to backend/.env and restart the server.")

    monkeypatch.setattr(llm_service, "get_llm", broken_get_llm)

    response = ask(client, session_id, "Hello?")

    assert response.status_code == 503
    assert "GROQ_API_KEY is missing" in response.json()["detail"]
    assert client.get("/api/chat/history", headers=headers(session_id)).json() == []


def test_retrieval_failure_returns_503(client, session_id, fake_llm, monkeypatch):
    upload_text(client, session_id, "dbms.txt", DBMS_NOTES)

    async def broken_retrieve(session_id, question):
        raise retrieve_service.RetrievalError("Could not search your notes right now. Please try again.")

    monkeypatch.setattr(retrieve_service, "retrieve_chunks", broken_retrieve)

    response = ask(client, session_id, "What does second normal form remove?")

    assert response.status_code == 503
    assert response.json()["detail"] == "Could not search your notes right now. Please try again."
    # The unanswered question is not left behind in history
    assert client.get("/api/chat/history", headers=headers(session_id)).json() == []


def test_error_while_streaming_is_reported_in_stream_and_not_saved(client, session_id, monkeypatch):
    from langchain_core.messages import AIMessageChunk

    class FailingStreamLLM:
        async def astream(self, messages):
            yield AIMessageChunk(content="Partial ")
            raise RuntimeError("Groq connection dropped")

    monkeypatch.setattr(llm_service, "get_llm", lambda **kwargs: FailingStreamLLM())

    response = ask(client, session_id, "What is an operating system?")

    # The 200 status was already sent, so the error arrives as an SSE event
    assert response.status_code == 200
    events = parse_sse(response.text)
    assert events[0] == {"type": "token", "content": "Partial "}
    assert events[-1] == {
        "type": "error",
        "message": "Something went wrong while generating the answer. Please try again.",
    }
    assert not any(event["type"] == "done" for event in events)

    # Neither the broken answer nor the unanswered question is kept in history
    history = client.get("/api/chat/history", headers=headers(session_id)).json()
    assert history == []


def test_history_is_untouched_after_failed_answer_and_retry_works(client, session_id, monkeypatch):
    """A failed answer (e.g. Groq rate limit) leaves no orphan question; asking again works."""
    from langchain_core.messages import AIMessageChunk

    upload_text(client, session_id, "dbms.txt", DBMS_NOTES)

    class RateLimitedLLM:
        async def astream(self, messages):
            raise RuntimeError("429 rate limit")
            yield  # pragma: no cover - makes this an async generator

    monkeypatch.setattr(llm_service, "get_llm", lambda **kwargs: RateLimitedLLM())
    failed_response = ask(client, session_id, "What does second normal form remove?")
    assert failed_response.status_code == 200
    failed = parse_sse(failed_response.text)
    assert [event["type"] for event in failed] == ["error"]
    assert client.get("/api/chat/history", headers=headers(session_id)).json() == []

    # Retry with a working model: the question is answered and only now saved
    class WorkingLLM:
        async def astream(self, messages):
            yield AIMessageChunk(content="Second normal form removes partial dependencies (dbms.txt, Part 1).")

    monkeypatch.setattr(llm_service, "get_llm", lambda **kwargs: WorkingLLM())
    events = ask_ok(client, session_id, "What does second normal form remove?")
    assert events[-1]["type"] == "done"
    assert [s["label"] for s in events[-1]["sources"]] == ["dbms.txt, Part 1"]
    history = client.get("/api/chat/history", headers=headers(session_id)).json()
    assert [m["role"] for m in history] == ["user", "assistant"]


def test_chat_rate_limit_returns_429(client, session_id, fake_llm, monkeypatch):
    monkeypatch.setattr(get_settings(), "chat_rate_limit_per_minute", 1)
    assert ask(client, session_id, "First question").status_code == 200

    second = ask(client, session_id, "Second question")

    assert second.status_code == 429
    assert "Too many requests" in second.json()["detail"]
    assert "retry-after" in {key.lower() for key in second.headers}
    # The blocked question was not saved
    history = client.get("/api/chat/history", headers=headers(session_id)).json()
    assert [m["content"] for m in history if m["role"] == "user"] == ["First question"]
    # Other sessions are not affected
    assert ask(client, "another-session", "Hello").status_code == 200


# ---------------------------------------------------------------------------
# History endpoints
# ---------------------------------------------------------------------------


def test_history_is_per_session_and_can_be_cleared(client, session_id, fake_llm):
    ask_ok(client, session_id, "Session A question")
    ask_ok(client, "session-b", "Session B question")

    history_a = client.get("/api/chat/history", headers=headers(session_id)).json()
    history_b = client.get("/api/chat/history", headers=headers("session-b")).json()
    assert [m["content"] for m in history_a if m["role"] == "user"] == ["Session A question"]
    assert [m["content"] for m in history_b if m["role"] == "user"] == ["Session B question"]
    assert all(isinstance(m["id"], int) and m["created_at"] for m in history_a)

    cleared = client.delete("/api/chat/history", headers=headers(session_id))
    assert cleared.status_code == 200
    assert cleared.json() == {"deleted": 2}
    assert client.get("/api/chat/history", headers=headers(session_id)).json() == []
    # Session B is untouched; clearing an empty history is harmless
    assert len(client.get("/api/chat/history", headers=headers("session-b")).json()) == 2
    assert client.delete("/api/chat/history", headers=headers(session_id)).json() == {"deleted": 0}


def test_new_chat_keeps_uploaded_files(client, session_id, make_fake_llm):
    upload_text(client, session_id, "dbms.txt", DBMS_NOTES)
    make_fake_llm(reply="Second normal form removes partial dependencies (dbms.txt, Part 1).")
    ask_ok(client, session_id, "What is second normal form?")

    client.delete("/api/chat/history", headers=headers(session_id))

    docs = client.get("/api/documents", headers=headers(session_id)).json()
    assert [doc["file_name"] for doc in docs] == ["dbms.txt"]
    # The notes still answer questions after the chat was cleared
    events = ask_ok(client, session_id, "What is second normal form?")
    assert [source["label"] for source in events[-1]["sources"]] == ["dbms.txt, Part 1"]


def test_chat_ip_rate_limit_applies_across_sessions(client, session_id, fake_llm, monkeypatch):
    monkeypatch.setattr(get_settings(), "chat_ip_rate_limit_per_minute", 1)
    assert ask(client, session_id, "First question").status_code == 200

    # Inventing a new session id does not get around the per-address limit
    second = ask(client, "another-fresh-session", "Second question")

    assert second.status_code == 429
    assert "Too many requests" in second.json()["detail"]
    assert client.get("/api/chat/history", headers=headers("another-fresh-session")).json() == []


def test_empty_model_reply_reports_an_error_and_saves_nothing(client, session_id, monkeypatch):
    from langchain_core.messages import AIMessageChunk

    class SilentLLM:
        async def astream(self, messages):
            if False:  # pragma: no cover - makes this an async generator
                yield AIMessageChunk(content="")
            return

    monkeypatch.setattr(llm_service, "get_llm", lambda **kwargs: SilentLLM())

    response = ask(client, session_id, "What is an operating system?")

    assert response.status_code == 200
    events = parse_sse(response.text)
    assert events == [{"type": "error", "message": "The AI did not return an answer. Please try again."}]
    assert client.get("/api/chat/history", headers=headers(session_id)).json() == []


def test_cancelled_stream_saves_nothing(session_id):
    """Stopping or closing the stream early must not leave an orphan question OR a partial answer."""
    import asyncio

    from langchain_core.messages import AIMessageChunk

    from app.routes import chat as chat_routes

    class SlowStreamLLM:
        async def astream(self, messages):
            yield AIMessageChunk(content="Partial ")
            yield AIMessageChunk(content="answer that never finishes")

    async def scenario():
        events = chat_routes.answer_events(SlowStreamLLM(), [], [], session_id, "What is paging?")
        first = await events.__anext__()
        assert '"type": "token"' in first and "Partial" in first
        # Mid-stream the exchange is not in the history yet (no half-saved question)
        assert db.get_messages(session_id) == []
        await events.aclose()  # Stop button / browser closed / client disconnected

    asyncio.run(scenario())

    assert db.get_messages(session_id) == []


def test_completed_stream_saves_question_and_answer(session_id):
    import asyncio

    from langchain_core.messages import AIMessageChunk

    from app.routes import chat as chat_routes

    class FastLLM:
        async def astream(self, messages):
            yield AIMessageChunk(content="Paging ")
            yield AIMessageChunk(content="moves pages between RAM and disk.")

    async def scenario():
        events = chat_routes.answer_events(
            FastLLM(),
            [],
            [{"doc_id": 1, "file_name": "os.txt", "page_or_slide": 1, "unit": "Part", "label": "os.txt, Part 1"}],
            session_id,
            "What is paging?",
        )
        return [event async for event in events]

    events = asyncio.run(scenario())

    assert any('"type": "done"' in event for event in events)
    history = db.get_messages(session_id)
    assert [message["role"] for message in history] == ["user", "assistant"]
    assert history[0]["content"] == "What is paging?"
    assert history[1]["content"] == "Paging moves pages between RAM and disk."
    assert history[1]["sources"][0]["label"] == "os.txt, Part 1"


def test_add_exchange_is_atomic(session_id, monkeypatch):
    """If saving the answer fails, the question is rolled back too (never half an exchange)."""
    import sqlite3

    real_connect = db._connect

    class FailOnAssistantInsert:
        def __init__(self, conn):
            self._conn = conn
            self._inserts = 0

        def execute(self, sql, *args):
            if sql.startswith("INSERT INTO messages"):
                self._inserts += 1
                if self._inserts == 2:
                    raise sqlite3.OperationalError("disk full")
            return self._conn.execute(sql, *args)

        def commit(self):
            return self._conn.commit()

        def rollback(self):
            return self._conn.rollback()

        def close(self):
            return self._conn.close()

    monkeypatch.setattr(db, "_connect", lambda: FailOnAssistantInsert(real_connect()))

    with pytest.raises(sqlite3.OperationalError):
        db.add_exchange(session_id, "What is paging?", "Paging moves pages.", [])

    monkeypatch.setattr(db, "_connect", real_connect)
    assert db.get_messages(session_id) == []


def test_notes_from_several_files_are_cited_separately(client, session_id, make_fake_llm):
    dbms = upload_text(client, session_id, "dbms.txt", DBMS_NOTES).json()
    os_notes = upload_text(client, session_id, "os.txt", OS_NOTES).json()
    make_fake_llm(reply="Normalization and operating system scheduling are different topics.")

    question = (
        "database normalization relational tables partial dependencies "
        "operating system kernel process scheduling"
    )
    events = ask_ok(client, session_id, question)

    sources = {source["label"]: source for source in events[-1]["sources"]}
    assert "dbms.txt, Part 1" in sources and sources["dbms.txt, Part 1"]["doc_id"] == dbms["id"]
    assert "os.txt, Part 1" in sources and sources["os.txt, Part 1"]["doc_id"] == os_notes["id"]
    assert all(source["unit"] == "Part" and source["page_or_slide"] == 1 for source in sources.values())
