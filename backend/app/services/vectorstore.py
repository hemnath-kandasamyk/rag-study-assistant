"""ChromaDB wrapper: stores chunk vectors and searches them for one session.

Every chunk is saved with metadata: doc_id, file_name, file_type, page_or_slide,
unit, session_id and chunk_index. Searches always filter by session_id, so one
visitor can never see another visitor's notes.
"""

from threading import Lock

import chromadb
from chromadb.config import Settings as ChromaSettings

from ..config import get_settings
from .chunk import Chunk


class VectorStoreError(Exception):
    """Raised when ChromaDB cannot be reached or a query fails."""


COLLECTION_NAME = "study_notes"

_client = None
_client_lock = Lock()


def _get_collection():
    """Open (once) the persistent ChromaDB collection used for notes."""
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                path = get_settings().chroma_dir
                path.mkdir(parents=True, exist_ok=True)
                try:
                    _client = chromadb.PersistentClient(
                        path=str(path),
                        settings=ChromaSettings(anonymized_telemetry=False),
                    )
                except Exception as exc:
                    raise VectorStoreError(
                        "Could not open the vector database (ChromaDB). Check that backend/data/chroma is writable."
                    ) from exc
    # Cosine space lets us turn Chroma's "distance" into a similarity score: similarity = 1 - distance
    try:
        return _client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
    except Exception as exc:
        raise VectorStoreError("Could not open the notes collection in ChromaDB.") from exc


def add_chunks(
    session_id: str,
    doc_id: int,
    file_name: str,
    file_type: str,
    chunks: list[Chunk],
    embeddings: list[list[float]],
) -> None:
    """Store all chunks of one document with their vectors and metadata."""
    if not chunks:
        return
    collection = _get_collection()

    # Vector id is "<doc_id>:<chunk_number>" (doc ids are unique, so these never clash)
    ids = [f"{doc_id}:{index}" for index in range(len(chunks))]
    documents = [chunk.text for chunk in chunks]
    metadatas = [
        {
            "doc_id": doc_id,
            "file_name": file_name,
            "file_type": file_type,
            "page_or_slide": chunk.page_or_slide,
            "unit": chunk.unit,
            "session_id": session_id,
            "chunk_index": index,
        }
        for index, chunk in enumerate(chunks)
    ]
    try:
        collection.add(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)
    except Exception as exc:
        raise VectorStoreError("Could not save the notes to the vector database. Please try again.") from exc


def search(session_id: str, query_embedding: list[float], top_k: int) -> list[dict]:
    """Return up to `top_k` chunks of this session, most similar first, with a similarity score."""
    collection = _get_collection()

    try:
        # Find out how many chunks this session has, so we never ask for more than exist
        existing = collection.get(where={"session_id": session_id}, include=[])
        available = len(existing.get("ids") or [])
        if available == 0:
            return []

        result = collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, available),
            where={"session_id": session_id},
            include=["documents", "metadatas", "distances"],
        )
    except Exception as exc:
        raise VectorStoreError("Could not search your notes right now. Please try again.") from exc

    # Chroma returns one list per query; we sent one query, so take index 0
    documents = (result.get("documents") or [[]])[0]
    metadatas = (result.get("metadatas") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]

    hits: list[dict] = []
    for text, metadata, distance in zip(documents, metadatas, distances):
        hits.append(
            {
                "text": text,
                # Cosine distance = 1 - cosine similarity
                "similarity": 1.0 - float(distance),
                "doc_id": int(metadata["doc_id"]),
                "file_name": metadata["file_name"],
                "page_or_slide": int(metadata["page_or_slide"]),
                "unit": metadata["unit"],
            }
        )
    hits.sort(key=lambda hit: hit["similarity"], reverse=True)
    return hits


def delete_document(doc_id: int) -> None:
    """Remove every vector that belongs to one document."""
    collection = _get_collection()
    try:
        collection.delete(where={"doc_id": doc_id})
    except Exception as exc:
        raise VectorStoreError("Could not delete the file's vectors right now. Please try again.") from exc
