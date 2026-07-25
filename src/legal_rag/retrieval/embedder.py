import logging
from functools import lru_cache

from langchain_huggingface import HuggingFaceEmbeddings

from src.legal_rag.config.settings import EMBEDDING_MODEL_NAME

logger = logging.getLogger(__name__)

@lru_cache(maxsize=1)  # don't want to reload this every call, model is ~1.3GB
def get_embeddings() -> HuggingFaceEmbeddings:
    logger.info(f"Loading embedding model: {EMBEDDING_MODEL_NAME}")
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL_NAME,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},  # BGE needs this, cosine sim is off otherwise
    )