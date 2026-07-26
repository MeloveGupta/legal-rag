import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.legal_rag.api.routes import router
from src.legal_rag.config.settings import NVIDIA_MODEL_NAME, EMBEDDING_MODEL_NAME

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # load everything up front so the first real request isn't the one
    # that waits 20-30s for models to load
    logger.info(f"starting up - LLM: {NVIDIA_MODEL_NAME} | embeddings: {EMBEDDING_MODEL_NAME}")

    from src.legal_rag.retrieval.embedder import get_embeddings
    get_embeddings()

    from src.legal_rag.retrieval.bm25 import get_bm25_index
    index = get_bm25_index()
    logger.info(f"BM25 index ready: {len(index.documents)} documents")

    from src.legal_rag.retrieval.reranker import _get_cross_encoder
    _get_cross_encoder()

    logger.info("ready to serve requests")

    yield

    logger.info("shutting down")


app = FastAPI(
    title="Legal RAG API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # fine for now, should lock this down before real users
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)