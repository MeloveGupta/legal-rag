import logging
from typing import List, Optional, Tuple

from langchain_chroma import Chroma
from langchain_core.documents import Document

from src.legal_rag.config.settings import (
    CHROMA_COLLECTION_NAME,
    CHROMA_DB_PATH,
    TOP_K_RESULTS,
)
from src.legal_rag.retrieval.embedder import get_embeddings

logger = logging.getLogger(__name__)


def get_vector_store() -> Chroma:
    return Chroma(
        collection_name=CHROMA_COLLECTION_NAME,
        embedding_function=get_embeddings(),
        persist_directory=CHROMA_DB_PATH,
    )


def add_documents(chunks: List[Document]) -> int:
    if not chunks:
        logger.warning("add_documents called with empty list")
        return 0

    logger.info(f"embedding and storing {len(chunks)} chunks...")
    get_vector_store().add_documents(chunks)

    # Invalidate BM25 cache so it rebuilds with new documents
    from src.legal_rag.retrieval.bm25 import invalidate_bm25_cache
    invalidate_bm25_cache()

    return len(chunks)


def similarity_search(
    query: str,
    k: int = TOP_K_RESULTS,
    file_name_filter: Optional[str] = None,
) -> List[Document]:
    vector_store = get_vector_store()
    where = {"file_name": file_name_filter} if file_name_filter else None
    results = vector_store.similarity_search(query, k=k, filter=where)
    logger.info(f"vector search: {len(results)} results (filter={file_name_filter or 'none'})")
    return results


def similarity_search_with_scores(
    query: str,
    k: int = TOP_K_RESULTS,
    file_name_filter: Optional[str] = None,
) -> List[Tuple[Document, float]]:
    # need the actual scores for this one, used in the RRF merge in hybrid.py
    vector_store = get_vector_store()
    where = {"file_name": file_name_filter} if file_name_filter else None
    return vector_store.similarity_search_with_score(query, k=k, filter=where)


def get_collection_stats() -> dict:
    vector_store = get_vector_store()
    count = vector_store._collection.count()
    return {
        "collection_name": CHROMA_COLLECTION_NAME,
        "total_chunks": count,
        "db_path": CHROMA_DB_PATH,
    }


def reset_collection() -> None:
    get_vector_store().delete_collection()

    # Invalidate BM25 cache since all documents are gone
    from src.legal_rag.retrieval.bm25 import invalidate_bm25_cache
    invalidate_bm25_cache()

    logger.warning("vector store wiped, all chunks gone")