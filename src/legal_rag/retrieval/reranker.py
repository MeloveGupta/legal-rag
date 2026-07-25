import logging
from functools import lru_cache
from typing import List, Tuple

from langchain_core.documents import Document
from sentence_transformers import CrossEncoder

from src.legal_rag.config.settings import TOP_K_RESULTS

logger = logging.getLogger(__name__)

RERANKER_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"


@lru_cache(maxsize=1)
def _get_cross_encoder() -> CrossEncoder:
    logger.info(f"Loading cross-encoder: {RERANKER_MODEL_NAME}")
    return CrossEncoder(RERANKER_MODEL_NAME, max_length=512)


def rerank(
    query: str,
    documents: List[Document],
    top_k: int = TOP_K_RESULTS,
) -> List[Tuple[Document, float]]:
    if not documents:
        logger.warning("reranker got empty document list")
        return []

    model = _get_cross_encoder()
    pairs = [(query, doc.page_content) for doc in documents]  # (query, passage) per candidate

    logger.info(f"reranking {len(pairs)} candidates")

    scores = model.predict(pairs)  # batch predict is way faster than one at a time
    scored_docs = sorted(zip(documents, scores), key=lambda x: x[1], reverse=True)
    top_results = scored_docs[:top_k]

    logger.info(f"top score: {top_results[0][1]:.4f} | bottom: {top_results[-1][1]:.4f}")
    return top_results