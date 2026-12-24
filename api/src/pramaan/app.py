"""The HTTP API."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, cast

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response

from pramaan import reading
from pramaan.contract import (
    MAX_QUESTION_LENGTH,
    ActOutline,
    ActSummary,
    Answer,
    DataSource,
    Health,
    MappingResult,
    Problem,
    ProvisionPage,
    Question,
    SearchResults,
    Stats,
)
from pramaan.law import ProvisionId
from pramaan.sample_answers import answer_from_samples
from pramaan.search import search_results
from pramaan.settings import Settings
from pramaan.store import MemoryStore, Pool, PostgresStore, Store


def _store(request: Request) -> Store:
    return cast(Store, request.app.state.store)


def _cache(response: Response) -> None:
    """The law changes rarely, so let the CDN answer repeat visits."""
    response.headers["Cache-Control"] = "public, max-age=0, s-maxage=3600"


StoreDep = Annotated[Store, Depends(_store)]
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": Problem}}


def create_app(store: Store | None = None) -> FastAPI:
    """Uses ``store`` when given. Otherwise the settings decide between database and sample."""
    database_url = None if store else Settings().database_url

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if database_url is None:
            app.state.store = store or MemoryStore.sample()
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
        store: StoreDep,
        limit: Annotated[int, Query(ge=1, le=50)] = 20,
    ) -> SearchResults:
        return search_results(store, q, limit)

    @app.get("/api/v1/mappings", dependencies=[Depends(_cache)])
    def get_mappings(provision_id: ProvisionId, store: StoreDep) -> list[MappingResult]:
        return reading.mapping_results(store, provision_id)

    @app.post("/api/v1/ask", responses={503: {"model": Problem}})
    def ask(body: Question, store: StoreDep) -> Answer:
        if store.data_source != DataSource.SAMPLE:
            raise HTTPException(503, "Answers are not available yet.")
        return answer_from_samples(body.question)

    return app


app = create_app()
