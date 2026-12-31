"""Application settings, loaded from environment variables and backend/.env."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Absolute path of the backend/ folder (this file lives in backend/app/config.py)
BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """All backend configuration in one place."""

    # Read values from backend/.env (ignored if the file is missing)
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM settings (Groq)
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_rewrite_model: str = "openai/gpt-oss-20b"  # fast model for follow-up rewriting

    # Storage (relative paths are resolved inside backend/)
    database_path: str = "data/app.db"
    chroma_path: str = "data/chroma"
    storage_path: str = "storage"

    # Embeddings (runs locally, free)
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    # Chunking: about 800 characters per chunk, 120 characters of overlap
    chunk_size: int = 800
    chunk_overlap: int = 120

    # Retrieval: fetch the top 5 chunks, drop any below the similarity threshold.
    # 0.27 was tuned with all-MiniLM-L6-v2: unrelated questions score below ~0.2, short
    # real questions ("how does a switch work") score ~0.28, clear ones 0.45+.
    retrieval_top_k: int = 5
    similarity_threshold: float = 0.27

    # Uploads
    max_file_size_mb: int = 20

    # Follow-ups: how many previous messages are sent to the LLM as context
    history_message_limit: int = 6

    # Simple rate limits (requests per minute; 0 turns a limit off).
    # Session ids come from the browser, so a per-address limit backs them up:
    # someone who keeps inventing new session ids still cannot flood the Groq key.
    chat_rate_limit_per_minute: int = 20
    upload_rate_limit_per_minute: int = 10
    chat_ip_rate_limit_per_minute: int = 60
    upload_ip_rate_limit_per_minute: int = 30

    # Frontend origins allowed to call the API (comma separated).
    # 5173 = Vite dev server, 4173 = Vite preview (production build).
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173"
    )

    def _resolve(self, value: str) -> Path:
        """Relative paths live inside backend/, absolute paths are kept as they are."""
        path = Path(value)
        return path if path.is_absolute() else BACKEND_DIR / path

    @property
    def database_file(self) -> Path:
        return self._resolve(self.database_path)

    @property
    def chroma_dir(self) -> Path:
        return self._resolve(self.chroma_path)

    @property
    def uploads_dir(self) -> Path:
        return self._resolve(self.storage_path) / "uploads"

    @property
    def cors_origin_list(self) -> list[str]:
        """Turn the comma-separated origins string into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Create the settings object once and reuse it (cached)."""
    return Settings()
