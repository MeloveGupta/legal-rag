"""Finds sections by meaning: makes a vector for each passage, and compares a question's with them.

A search compares signs first, which is fast and exact enough to pick a shortlist, and then
scores the shortlist with the full numbers.
"""

import logging
from collections.abc import Sequence

from pramaan.embeddings import EMBEDDING_MODELS, Cloudflare, EmbeddingModel
from pramaan.models import ModelUnavailable
from pramaan.store import Found, Pool, PostgresStore, database_bytes

logger = logging.getLogger(__name__)

MODEL: EmbeddingModel = next(m for m in EMBEDDING_MODELS if "qwen" in m.name)
SIZE = 768
"""Qwen's vectors can be cut short. The rest of the numbers would not fit in the free database."""
SAVED_AT_ONCE = 128
READY_SHARE = 0.99
MOST_BYTES = 490_000_000
"""Neon's free database holds half a gigabyte. A full one could no longer save answers."""


def _written(numbers: Sequence[float]) -> str:
    return "[" + ",".join(f"{number:.6g}" for number in numbers[:SIZE]) + "]"


class SearchByMeaning:
    def __init__(self, store: PostgresStore, cloudflare: Cloudflare) -> None:
        self._store = store
        self._cloudflare = cloudflare
        self._ready = False

    def __call__(self, query: str, act_ids: Sequence[str], limit: int) -> list[Found]:
        """Nothing when vectors are missing or Cloudflare fails, and then keywords have to do."""
        self._ready = self._ready or self._store.meaning_is_ready()
        if not self._ready:
            return []
        try:
            [numbers] = self._cloudflare.embed(MODEL, [MODEL.for_query(query)])
        except ModelUnavailable as error:
            logger.warning("Searching by keywords only: %s", error)
            return []
        return self._store.nearest(_written(numbers), act_ids, limit)


def make_vectors(pool: Pool, cloudflare: Cloudflare, most: int) -> tuple[int, int]:
    """Makes up to ``most`` missing vectors. Returns how many it made and how many are missing.

    Each group is saved at once, so when the free allowance runs out, nothing is lost."""
    made = 0
    while made < most:
        if database_bytes(pool) > MOST_BYTES:
            print("Stopped: the database is nearly full.")
            break
        with pool.connection() as conn:
            rows = conn.execute(
                """
                select distinct on (p.text_id) p.text_id, a.title, p.heading, p.body
                from passages p join acts a on a.id = p.act_id
                left join vectors v on v.text_id = p.text_id
                where v.text_id is null and p.text_id is not null
                limit %s
                """,
                (min(SAVED_AT_ONCE * 20, most - made),),
            ).fetchall()
        if not rows:
            break
        for start in range(0, len(rows), SAVED_AT_ONCE):
            group = rows[start : start + SAVED_AT_ONCE]
            texts = [MODEL.for_text(title, heading, body) for _, title, heading, body in group]
            try:
                vectors = cloudflare.embed(MODEL, texts)
            except ModelUnavailable as error:
                print(f"Stopped: {error}")
                return made, _finish(pool)
            with pool.connection() as conn, conn.cursor() as cursor:
                cursor.executemany(
                    "insert into vectors values (%s, %s) on conflict do nothing",
                    [(row[0], _written(v)) for row, v in zip(group, vectors, strict=True)],
                )
            made += len(group)
        print(f"Made {made} vectors.", flush=True)
    return made, _finish(pool)


def _finish(pool: Pool) -> int:
    """Lets search use the new vectors. Returns how many passages still have none."""
    with pool.connection() as conn:
        conn.execute(
            """
            insert into signs
            select p.unit_id, p.position, p.act_id, p.text_id, binary_quantize(v.numbers)
            from passages p join vectors v on v.text_id = p.text_id
            on conflict do nothing
            """
        )
        row = conn.execute(
            "select (select count(*) from passages), (select count(*) from signs)"
        ).fetchone()
        assert row
        total, done = row
        conn.execute("update meaning set ready = %s", (done >= READY_SHARE * max(total, 1),))
        if done == total:
            conn.execute(
                "delete from vectors v where not exists "
                "(select from passages p where p.text_id = v.text_id)"
            )
    return int(total - done)
