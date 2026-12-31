"""Local embeddings using sentence-transformers/all-MiniLM-L6-v2 (free, runs on this machine).

The model is loaded only once: the server warms it up at startup (the very first run
downloads about 90 MB from Hugging Face, so that first start needs internet access).
It is also loaded on first use if the warm-up was skipped or failed.
"""

from threading import Lock

from ..config import get_settings


class EmbeddingError(Exception):
    """Raised when the embedding model cannot be loaded or fails."""


_model = None
_model_lock = Lock()


def _get_model():
    """Load the SentenceTransformer model once (thread-safe)."""
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                model_name = get_settings().embedding_model
                try:
                    from sentence_transformers import SentenceTransformer
                except Exception as exc:  # pragma: no cover - broken installation
                    raise EmbeddingError(
                        f"Could not load the embedding model '{model_name}'. "
                        "Reinstall the backend requirements (sentence-transformers)."
                    ) from exc

                try:
                    # Fast path: use the copy already downloaded on this machine (no internet call)
                    _model = SentenceTransformer(model_name, local_files_only=True)
                except Exception:
                    # First run (or an incomplete cache): download it from Hugging Face
                    try:
                        _model = SentenceTransformer(model_name)
                    except Exception as exc:
                        raise EmbeddingError(
                            f"Could not load the embedding model '{model_name}'. "
                            "The first run needs internet access to download it. "
                            "Please check your connection and try again."
                        ) from exc
    return _model


def warm_up() -> None:
    """Load the embedding model now (called at server startup so the first upload/question is fast)."""
    _get_model()


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Turn texts into vectors. Vectors are normalized so cosine similarity works well."""
    if not texts:
        return []
    model = _get_model()
    try:
        vectors = model.encode(
            texts,
            batch_size=32,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
    except Exception as exc:
        raise EmbeddingError("Could not create embeddings for the text. Please try again.") from exc
    # Convert numpy arrays to plain Python float lists (needed for ChromaDB)
    return [[float(value) for value in vector] for vector in vectors]


def embed_query(text: str) -> list[float]:
    """Embed a single question (same model as the documents)."""
    return embed_texts([text])[0]
