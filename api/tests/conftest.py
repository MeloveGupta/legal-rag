import os
from collections.abc import Iterator

import pytest

from pramaan.migrate import migrate
from pramaan.store import (
    MemoryStore,
    Pool,
    PostgresStore,
    Store,
    count_words,
    save_act,
    save_mappings,
)


@pytest.fixture(scope="session")
def sample() -> MemoryStore:
    return MemoryStore.sample()


@pytest.fixture(scope="session")
def pool() -> Iterator[Pool]:
    """An empty, migrated database. Set TEST_DATABASE_URL to a database that may be wiped."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("TEST_DATABASE_URL must be set in CI")
        pytest.skip("TEST_DATABASE_URL is not set")
    with Pool(url, min_size=1) as pool:
        with pool.connection() as conn:
            conn.execute("drop schema public cascade")
            conn.execute("create schema public")
        migrate(pool)
        yield pool


@pytest.fixture(scope="session")
def database(pool: Pool, sample: MemoryStore) -> PostgresStore:
    for act in sample._acts.values():
        save_act(pool, act)
    count_words(pool)
    save_mappings(pool, sample._mappings)
    return PostgresStore(pool)


@pytest.fixture(params=["memory", "postgres"])
def store(request: pytest.FixtureRequest) -> Store:
    """Runs a test against both stores, so they cannot drift apart."""
    name = "sample" if request.param == "memory" else "database"
    found: Store = request.getfixturevalue(name)
    return found
