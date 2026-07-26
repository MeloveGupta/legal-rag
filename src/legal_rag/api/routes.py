import logging
import time

from fastapi import APIRouter, HTTPException

from src.legal_rag.api.schemas import (
    HealthResponse,
    QueryRequest,
    QueryResponse,
    SourceSchema,
    StatsResponse,
)
from src.legal_rag.config.settings import (
    EMBEDDING_MODEL_NAME,
    NVIDIA_MODEL_NAME,
)
from src.legal_rag.generation.generator import answer_query
from src.legal_rag.retrieval.vector_store import get_collection_stats

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health_check():
    return HealthResponse(
        status="ok",
        model=NVIDIA_MODEL_NAME,
        embedding_model=EMBEDDING_MODEL_NAME,
    )


@router.get("/stats", response_model=StatsResponse)
def collection_stats():
    try:
        stats = get_collection_stats()
        return StatsResponse(**stats)
    except Exception as e:
        logger.error(f"stats error: {e}")
        raise HTTPException(status_code=500, detail="Could not retrieve stats.")


@router.post("/query", response_model=QueryResponse)
def query(request: QueryRequest):
    logger.info(f"query received: '{request.query[:80]}'")
    start = time.time()

    # nvidia's api times out sometimes, retry a couple times before giving up
    last_error = None
    for attempt in range(3):
        try:
            response = answer_query(
                query=request.query,
                k=request.k,
                prompt_version=request.prompt_version,
            )
            break
        except Exception as e:
            last_error = e
            logger.warning(f"attempt {attempt + 1}/3 failed: {e}")
            if attempt < 2:
                time.sleep(5 * (attempt + 1))   # 5s then 10s
    else:
        logger.error(f"all 3 attempts failed: {last_error}")
        raise HTTPException(status_code=500, detail="An error occurred while processing your query.")

    latency_ms = int((time.time() - start) * 1000)
    logger.info(f"done in {latency_ms}ms | answered={response.answered} | sources={len(response.sources)}")

    sources = [
        SourceSchema(
            file_name=src.file_name,
            source=src.source,
            page=src.page,
            chunk_index=src.chunk_index,
            total_chunks=src.total_chunks,
            rerank_score=round(src.rerank_score, 4),
            content_preview=src.content_preview,
        )
        for src in response.sources
    ]

    return QueryResponse(
        query=response.query,
        answer=response.answer,
        answered=response.answered,
        sources=sources,
        prompt_version=response.prompt_version,
        latency_ms=latency_ms,
    )