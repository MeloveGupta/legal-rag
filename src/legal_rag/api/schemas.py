from typing import List

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=5,
        max_length=1000,
        examples=["What does Article 21 say about right to life?"],
    )
    k: int = Field(default=5, ge=1, le=10)
    prompt_version: str = Field(default="v2")


class SourceSchema(BaseModel):
    file_name: str
    source: str
    page: int
    chunk_index: int
    total_chunks: int
    rerank_score: float
    content_preview: str


class QueryResponse(BaseModel):
    query: str
    answer: str
    answered: bool
    sources: List[SourceSchema]
    prompt_version: str
    latency_ms: int


class HealthResponse(BaseModel):
    status: str
    model: str
    embedding_model: str


class StatsResponse(BaseModel):
    collection_name: str
    total_chunks: int
    db_path: str