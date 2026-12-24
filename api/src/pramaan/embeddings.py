"""Turns text into vectors, and scores passages against a question, with Cloudflare's models."""

import time
from collections.abc import Sequence
from typing import Any, NamedTuple

import httpx

from pramaan.models import ModelUnavailable
from pramaan.passages import Passage

BATCH = 50
ATTEMPTS = 5
TASK = "Given a question about Indian law, retrieve the statute sections that answer it"


class EmbeddingModel(NamedTuple):
    """An embedding model, with the wording that its makers ask for around each text."""

    name: str
    query: str
    passage: str

    def for_query(self, question: str) -> str:
        return self.query.format(question=question)

    def for_passage(self, act_title: str, passage: Passage) -> str:
        title = f"{act_title}, {passage.heading}" if passage.heading else act_title
        return self.passage.format(title=title, body=passage.body)


EMBEDDING_MODELS = (
    EmbeddingModel(
        "@cf/google/embeddinggemma-2",
        query="task: search result | query: {question}",
        passage="title: {title} | text: {body}",
    ),
    EmbeddingModel(
        "@cf/qwen/qwen3-embedding-0.6b",
        query=f"Instruct: {TASK}\nQuery: {{question}}",
        passage="{title}\n{body}",
    ),
    EmbeddingModel("@cf/baai/bge-m3", query="{question}", passage="{title}\n{body}"),
)
RERANKER = "@cf/baai/bge-reranker-base"


class Cloudflare:
    def __init__(self, account_id: str, api_token: str, client: httpx.Client | None = None) -> None:
        self._url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai"
        self._headers = {"Authorization": f"Bearer {api_token}"}
        self._client = client or httpx.Client(timeout=60)

    def _post(self, path: str, body: dict[str, Any]) -> Any:
        problem = ""
        for attempt in range(ATTEMPTS):
            if attempt:
                time.sleep(2**attempt)
            try:
                response = self._client.post(self._url + path, headers=self._headers, json=body)
            except httpx.TransportError as error:
                problem = type(error).__name__
                continue
            if response.is_success:
                return response.json()
            problem = f"{response.status_code} {response.text[:300]}"
            if response.status_code < 500 and response.status_code != httpx.codes.TOO_MANY_REQUESTS:
                break
        raise ModelUnavailable(f"{path}: {problem}")

    def embed(self, model: str, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH):
            batch = list(texts[start : start + BATCH])
            reply = self._post("/v1/embeddings", {"model": model, "input": batch})
            rows = sorted(reply["data"], key=lambda row: row["index"])
            if len(rows) != len(batch):
                raise ModelUnavailable(f"{model} returned {len(rows)} of {len(batch)} vectors.")
            vectors += [row["embedding"] for row in rows]
        return vectors

    def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        """How well each text answers the question. Higher is better."""
        reply = self._post(
            f"/run/{RERANKER}",
            {"query": query, "contexts": [{"text": text} for text in texts]},
        )
        scores = [float("-inf")] * len(texts)
        for row in reply["result"]["response"]:
            scores[row["id"]] = row["score"]
        return scores
