"""Shared pytest setup: temporary folders, deterministic fake embeddings and a fake LLM.

Tests never call Groq and never load the real sentence-transformers model, so they
are fast and work without an API key or internet connection.
"""

import hashlib
import math
import os
import re
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

# --- Point the app at throwaway folders BEFORE importing it -----------------
TMP_ROOT = Path(tempfile.mkdtemp(prefix="rag-study-tests-"))
os.environ["DATABASE_PATH"] = str(TMP_ROOT / "test.db")
os.environ["CHROMA_PATH"] = str(TMP_ROOT / "chroma")
os.environ["STORAGE_PATH"] = str(TMP_ROOT / "storage")
os.environ["GROQ_API_KEY"] = "test-key"
os.environ["GROQ_MODEL"] = "openai/gpt-oss-120b"
# The fake embeddings below are bag-of-words vectors; 0.2 separates related from unrelated text
os.environ["SIMILARITY_THRESHOLD"] = "0.2"
# Keep rate limits out of the way; the rate-limit tests change the limit itself
os.environ["CHAT_RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["UPLOAD_RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["CHAT_IP_RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["UPLOAD_IP_RATE_LIMIT_PER_MINUTE"] = "1000"

# Make `app` importable when pytest is started from the backend folder
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.messages import AIMessage, AIMessageChunk  # noqa: E402

from app import rate_limit  # noqa: E402
from app.main import app  # noqa: E402
from app.services import embeddings, llm as llm_service  # noqa: E402

# The server warms up the real embedding model at startup; tests never load it
embeddings.warm_up = lambda: None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Fake embeddings: hash each meaningful word into a 256-dimension vector
# ---------------------------------------------------------------------------

DIMENSIONS = 1024  # large enough that unrelated words rarely share a bucket

# Small words are ignored so two unrelated sentences do not look similar just
# because they both contain "is", "the", "what", ...
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "am", "of", "in", "on", "at",
    "to", "for", "with", "and", "or", "but", "if", "then", "than", "that", "this", "these",
    "those", "it", "its", "as", "by", "from", "about", "into", "can", "could", "should",
    "would", "will", "do", "does", "did", "have", "has", "had", "what", "which", "who",
    "whom", "whose", "when", "where", "why", "how", "explain", "give", "tell", "show", "me",
    "my", "your", "our", "their", "you", "we", "they", "i", "one", "some", "any", "there",
}


def fake_vector(text: str) -> list[float]:
    """Deterministic bag-of-words vector, normalized to length 1."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    tokens = [word for word in words if word not in STOPWORDS and len(word) > 1]
    if not tokens:
        # Every text needs a non-zero vector; cosine distance with a zero vector is undefined
        tokens = [re.sub(r"\s+", "_", text.lower().strip()) or "empty"]

    vector = [0.0] * DIMENSIONS
    for token in tokens:
        # blake2b is stable between Python runs (unlike the built-in hash()) and mixes well
        bucket = int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "big") % DIMENSIONS
        vector[bucket] += 1.0

    length = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / length for value in vector]


@pytest.fixture(autouse=True)
def use_fake_embeddings(monkeypatch):
    """Replace the real sentence-transformers calls in every test."""
    monkeypatch.setattr(embeddings, "embed_texts", lambda texts: [fake_vector(t) for t in texts])
    monkeypatch.setattr(embeddings, "embed_query", lambda text: fake_vector(text))


# ---------------------------------------------------------------------------
# Fake LLM: streams a canned reply in small pieces and "rewrites" follow-ups
# ---------------------------------------------------------------------------

class FakeLLM:
    """Stands in for ChatGroq. Records the prompts it receives so tests can inspect them."""

    def __init__(self, reply: str | None = None, rewrite: str = "Rewritten standalone question"):
        self.reply = reply or "This isn't in your notes.\n\nA clear general answer."
        self.rewrite = rewrite
        self.stream_calls: list[list] = []  # message lists passed to astream()
        self.invoke_calls: list[list] = []  # message lists passed to ainvoke() (rewrites)

    async def astream(self, messages):
        self.stream_calls.append(messages)
        # Send the answer in small pieces, like a real token stream
        for start in range(0, len(self.reply), 10):
            yield AIMessageChunk(content=self.reply[start : start + 10])

    async def ainvoke(self, messages):
        self.invoke_calls.append(messages)
        return AIMessage(content=self.rewrite)


@pytest.fixture
def fake_llm(monkeypatch):
    """Patch the LLM factory used by the chat route to return a FakeLLM."""
    fake = FakeLLM()
    monkeypatch.setattr(llm_service, "get_llm", lambda **kwargs: fake)
    return fake


@pytest.fixture
def make_fake_llm(monkeypatch):
    """Factory version of fake_llm for tests that need custom replies."""
    def _make(**kwargs):
        fake = FakeLLM(**kwargs)
        monkeypatch.setattr(llm_service, "get_llm", lambda **ignored: fake)
        return fake

    return _make


# ---------------------------------------------------------------------------
# App client and small helpers
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def client():
    """TestClient that runs the FastAPI lifespan (creates the SQLite tables)."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def session_id():
    """A fresh session id per test, so tests cannot see each other's data."""
    return f"test-{uuid.uuid4().hex[:12]}"


@pytest.fixture(autouse=True)
def clean_rate_limits():
    rate_limit.reset_rate_limits()
    yield
    rate_limit.reset_rate_limits()


@pytest.fixture(autouse=True)
def clean_llm_cache():
    """Start and end every test with no cached Groq clients."""
    llm_service.clear_llm_cache()
    yield
    llm_service.clear_llm_cache()


def headers(session_id: str) -> dict:
    return {"X-Session-Id": session_id}


def upload_file(client: TestClient, session_id: str, file_name: str, data: bytes):
    """POST /api/documents with one file."""
    return client.post(
        "/api/documents",
        headers=headers(session_id),
        files={"file": (file_name, data, "application/octet-stream")},
    )


def upload_text(client: TestClient, session_id: str, file_name: str, text: str):
    return upload_file(client, session_id, file_name, text.encode("utf-8"))


def parse_sse(body: str) -> list[dict]:
    """Turn an SSE response body into a list of JSON events."""
    events: list[dict] = []
    for line in body.splitlines():
        if line.startswith("data: "):
            import json

            events.append(json.loads(line[len("data: ") :]))
    return events


def answer_text(events: list[dict]) -> str:
    """Join the token events back into the full answer text."""
    return "".join(event["content"] for event in events if event["type"] == "token")


# Sample notes used by several chat and document tests
DBMS_NOTES = (
    "Database normalization is a technique for organizing tables in a relational database to reduce "
    "redundancy and improve data integrity. First normal form removes repeating groups. "
    "Second normal form removes partial dependencies on a composite key. "
    "Third normal form removes transitive dependencies."
)

OS_NOTES = (
    "An operating system manages computer hardware and software resources. "
    "The kernel is the core part of the operating system that talks to the hardware. "
    "Process scheduling decides which program runs on the CPU next."
)
