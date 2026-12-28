"""The HTTP API."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, cast

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response

from pramaan import answering, reading
from pramaan.contract import (
    MAX_QUESTION_LENGTH,
    ActOutline,
    ActSummary,
    Answer,
    AnswerStatus,
    DataSource,
    Health,
    MappingResult,
    Problem,
    ProvisionPage,
    Question,
    SearchResults,
    Stats,
)
from pramaan.embeddings import Cloudflare
from pramaan.law import ProvisionId
from pramaan.ledger import Ledger
from pramaan.meaning import SearchByMeaning
from pramaan.models import ChatModel, FirstAvailable, ModelUnavailable, OpenAICompatible
from pramaan.sample_answers import answer_from_samples
from pramaan.search import MeaningSearch, search_results
from pramaan.settings import Settings
from pramaan.store import MemoryStore, Pool, PostgresStore, Store

logger = logging.getLogger(__name__)
EMBEDDING_TIMEOUT_SECONDS = 4.0


def _store(request: Request) -> Store:
    return cast(Store, request.app.state.store)


def cloudflare_chat(settings: Settings, model: str, *, thinks: bool = True) -> ChatModel | None:
    if not (settings.cloudflare_account_id and settings.cloudflare_api_token):
        return None
    return OpenAICompatible(
        f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id}/ai/v1",
        settings.cloudflare_api_token.get_secret_value(),
        model,
        enforces_schema=False,
        thinks=thinks,
    )


def groq_chat(settings: Settings, model: str) -> ChatModel | None:
    if not settings.groq_api_key:
        return None
    return OpenAICompatible(
        "https://api.groq.com/openai/v1",
        settings.groq_api_key.get_secret_value(),
        model,
        enforces_schema=True,
    )


def chat_model(settings: Settings) -> ChatModel | None:
    """The models that have keys, in the order they are tried. None when there are no keys."""
    models = [
        model
        for model in (
            groq_chat(settings, settings.groq_model),
            cloudflare_chat(settings, settings.cloudflare_model, thinks=False),
        )
        if model
    ]
    return FirstAvailable(models) if models else None


def search_by_meaning(settings: Settings, store: PostgresStore) -> MeaningSearch | None:
    if not (settings.cloudflare_account_id and settings.cloudflare_api_token):
        return None
    # One quick try: keywords are there when it fails, and a visitor is waiting.
    cloudflare = Cloudflare(
        settings.cloudflare_account_id,
        settings.cloudflare_api_token.get_secret_value(),
        httpx.Client(timeout=EMBEDDING_TIMEOUT_SECONDS),
        attempts=1,
    )
    return SearchByMeaning(store, cloudflare)


class Answerer:
    """Answers from the database, saving answers and limiting how many each visitor can ask for."""

    def __init__(
        self,
        store: Store,
        model: ChatModel,
        ledger: Ledger,
        by_meaning: MeaningSearch | None = None,
    ) -> None:
        self._by_meaning = by_meaning
        self._store = store
        self._model = model
        self._ledger = ledger

    def ask(self, question: str, address: str) -> Answer:
        remembered = self._ledger.recall(question)
        if remembered:
            return remembered
        if not self._ledger.admit(address):
            raise HTTPException(429, "You have asked a lot today. Please come back tomorrow.")
        try:
            answer = answering.answer(self._store, self._model, question, self._by_meaning)
        except ModelUnavailable as error:
            logger.warning("No answer: %s", error)
            raise HTTPException(503, "The AI service is not responding. Try again soon.") from None
        if answer.status != AnswerStatus.LIMIT_REACHED:
            self._ledger.remember(answer)
        return answer


def _address(request: Request) -> str:
    """The visitor's address. Vercel sets this header itself, so a visitor cannot fake it."""
    host = request.client.host if request.client else "unknown"
    return request.headers.get("x-vercel-forwarded-for", host)


def _cache(response: Response) -> None:
    """The law changes rarely, so let the CDN answer repeat visits."""
    response.headers["Cache-Control"] = "public, max-age=0, s-maxage=3600"


StoreDep = Annotated[Store, Depends(_store)]
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": Problem}}


def create_app(store: Store | None = None, answerer: Answerer | None = None) -> FastAPI:
    """Uses ``store`` when given. Otherwise the settings decide between database and sample."""
    settings = Settings()
    database_url = None if store else settings.database_url

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if database_url is None:
            app.state.store = store or MemoryStore.sample()
            app.state.by_meaning = None
            app.state.answerer = answerer
            yield
            return
        # Neon's pooler does not keep prepared statements between transactions.
        with Pool(
            database_url.get_secret_value(),
            min_size=0,
            max_size=4,
            check=Pool.check_connection,
            kwargs={"prepare_threshold": None},
        ) as pool:
            app.state.store = PostgresStore(pool)
            app.state.by_meaning = search_by_meaning(settings, app.state.store)
            model = chat_model(settings)
            ledger = Ledger(
                pool,
                secret=database_url.get_secret_value(),
                version=f"{answering.VERSION} {settings.cloudflare_model} {settings.groq_model}",
                questions_per_visitor=settings.questions_per_visitor,
            )
            app.state.answerer = (
                Answerer(app.state.store, model, ledger, app.state.by_meaning) if model else None
            )
            yield

    app = FastAPI(
        title="Pramaan API",
        version="2.0.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        generate_unique_id_function=lambda route: route.name,
    )

    @app.get("/api/health")
    def health(store: StoreDep) -> Health:
        return Health(data=store.data_source)

    @app.get("/api/v1/stats", dependencies=[Depends(_cache)])
    def stats(store: StoreDep) -> Stats:
        acts = store.acts()
        return Stats(data=store.data_source, acts=len(acts), units=sum(a.units for a in acts))

    @app.get("/api/v1/acts", dependencies=[Depends(_cache)])
    def list_acts(store: StoreDep) -> list[ActSummary]:
        return store.acts()

    @app.get("/api/v1/acts/{act_id}", responses=NOT_FOUND, dependencies=[Depends(_cache)])
    def get_act(act_id: str, store: StoreDep) -> ActOutline:
        found = reading.outline(store, act_id)
        if found is None:
            raise HTTPException(404, f"There is no Act with the id {act_id}.")
        return found

    @app.get(
        "/api/v1/provisions/{provision_id:path}",
        responses=NOT_FOUND,
        dependencies=[Depends(_cache)],
    )
    def get_provision(provision_id: str, store: StoreDep) -> ProvisionPage:
        found = reading.provision_page(store, provision_id)
        if found is None:
            raise HTTPException(404, f"There is no provision with the id {provision_id}.")
        return found

    @app.get("/api/v1/search", dependencies=[Depends(_cache)])
    def get_search(
        q: Annotated[str, Query(min_length=2, max_length=MAX_QUESTION_LENGTH)],
        request: Request,
        store: StoreDep,
        limit: Annotated[int, Query(ge=1, le=50)] = 20,
    ) -> SearchResults:
        return search_results(store, q, limit, request.app.state.by_meaning)

    @app.get("/api/v1/mappings", dependencies=[Depends(_cache)])
    def get_mappings(provision_id: ProvisionId, store: StoreDep) -> list[MappingResult]:
        return reading.mapping_results(store, provision_id)

    @app.post("/api/v1/ask", responses={429: {"model": Problem}, 503: {"model": Problem}})
    def ask(body: Question, request: Request, store: StoreDep) -> Answer:
        answerer: Answerer | None = request.app.state.answerer
        if answerer:
            return answerer.ask(body.question, _address(request))
        if store.data_source != DataSource.SAMPLE:
            raise HTTPException(503, "Answers are not available yet.")
        return answer_from_samples(body.question)

    return app


app = create_app()
