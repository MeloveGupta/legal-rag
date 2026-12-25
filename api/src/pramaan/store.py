"""Where the API reads the law from: Postgres, or Acts held in memory."""

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from hashlib import sha256
from importlib import resources
from typing import Any, NamedTuple, Protocol
from uuid import NAMESPACE_URL, uuid5

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import TypeAdapter

from pramaan.contract import ActSummary, DataSource
from pramaan.law import UNITS, Act, ActStatus, Mapping, Provision
from pramaan.passages import Passage, passages
from pramaan.references import NamedUnit

Pool = ConnectionPool[Any]
Row = dict[str, Any]
SKELETON_TEXT_LENGTH = 200
TEXTS = uuid5(NAMESPACE_URL, "pramaan/passages")
# Change this when Acts are stored or cut into passages differently, so that all load again.
LAYOUT = 1
SAVED_BETWEEN_CLEANING = 50


class Found(NamedTuple):
    """A section that a search found, with the passage that matched best."""

    passage: Passage
    act_id: str
    act_title: str
    score: float
    also: tuple[str, ...] = ()
    """The next best passages of the same section, for one too long to read whole."""


class Store(Protocol):
    data_source: DataSource

    def acts(self) -> list[ActSummary]: ...

    def skeleton(self, act_id: str) -> Act | None:
        """The Act down to its units. Small enough to load on every page.

        The only text kept is the start of units that have no heading.
        """
        ...

    def provision(self, provision_id: str) -> Provision | None:
        """One provision with everything under it."""
        ...

    def mappings(self, provision_id: str) -> list[Mapping]:
        """Mappings that have this provision, or anything under it, on either side."""
        ...

    def units(self, unit: NamedUnit) -> list[Found]:
        """The sections that a question names. Several when the name is not exact."""
        ...

    def enclosing_unit(self, provision_id: str) -> list[Found]:
        """The section that a provision is, or sits in. Empty when it is not loaded."""
        ...

    def keyword_search(self, query: str, act_ids: Sequence[str], limit: int) -> list[Found]:
        """The best sections for a query, best first.

        Looks in the given Acts, or in every Act that is not repealed when there are none.
        """
        ...


def summarise(act: Act) -> ActSummary:
    return ActSummary(
        id=act.id,
        title=act.title,
        cite_as=act.cite_as,
        aliases=act.aliases,
        year=act.year,
        status=act.status,
        units=sum(p.kind in UNITS for p in act.walk()),
        is_sample=act.is_sample,
    )


def _outlined(provision: Provision) -> Provision:
    keeps_text = provision.kind in UNITS and not provision.heading
    children = () if provision.kind in UNITS else provision.children
    return provision.model_copy(
        update={
            "text": provision.text[:SKELETON_TEXT_LENGTH] if keeps_text else "",
            "amendment_notes": (),
            "children": tuple(_outlined(child) for child in children),
        }
    )


class MemoryStore:
    data_source = DataSource.SAMPLE

    def __init__(self, acts: Iterable[Act], mappings: Iterable[Mapping] = ()) -> None:
        self._acts = {act.id: act for act in acts}
        self._mappings = list(mappings)

    @classmethod
    def sample(cls) -> "MemoryStore":
        folder = resources.files("pramaan") / "sample"
        acts = [
            Act.model_validate_json(path.read_text("utf-8"))
            for path in sorted((folder / "acts").iterdir(), key=lambda p: p.name)
        ]
        mappings = TypeAdapter(list[Mapping]).validate_json(
            (folder / "mappings.json").read_text("utf-8")
        )
        return cls(acts, mappings)

    def acts(self) -> list[ActSummary]:
        return sorted((summarise(act) for act in self._acts.values()), key=lambda a: a.title)

    def skeleton(self, act_id: str) -> Act | None:
        act = self._acts.get(act_id)
        if act is None:
            return None
        return act.model_copy(update={"provisions": tuple(_outlined(p) for p in act.provisions)})

    def provision(self, provision_id: str) -> Provision | None:
        act = self._acts.get(provision_id.split("/")[0])
        if act is None:
            return None
        return next((p for p in act.walk() if p.id == provision_id), None)

    def mappings(self, provision_id: str) -> list[Mapping]:
        def within(id_: str | None) -> bool:
            return id_ is not None and f"{id_}/".startswith(f"{provision_id}/")

        return [m for m in self._mappings if within(m.old_id) or within(m.new_id)]

    def _passages(self) -> list[tuple[Act, Passage]]:
        return [(act, passage) for act in self._acts.values() for passage in passages(act)]

    def units(self, unit: NamedUnit) -> list[Found]:
        act = self._acts.get(unit.act_id)
        if act is None:
            return []
        wanted = {
            p.id
            for p in act.walk()
            if p.kind in UNITS
            and (unit.kind is None or p.kind == unit.kind)
            and (p.number or "").lower() == unit.number.lower()
        }
        return [
            Found(p, act.id, act.title, 1.0)
            for p in passages(act)
            if p.unit_id in wanted
            and p.position == 0
            and (unit.order is None or f"Order {unit.order}, " in p.label)
        ]

    def enclosing_unit(self, provision_id: str) -> list[Found]:
        return [
            Found(passage, act.id, act.title, 1.0)
            for act, passage in self._passages()
            if passage.position == 0 and f"{provision_id}/".startswith(f"{passage.unit_id}/")
        ]

    def keyword_search(self, query: str, act_ids: Sequence[str], limit: int) -> list[Found]:
        """Counts shared words. Good enough for the sample, which is all this store holds."""

        def words(text: str) -> set[str]:
            return {w[:5] for w in re.findall(r"\w+", text.lower()) if len(w) > 3}

        best: dict[str, Found] = {}
        for act, passage in self._passages():
            if act.id not in act_ids and (act_ids or act.status == ActStatus.REPEALED):
                continue
            heading = words(passage.heading or "")
            shared = words(query) & (heading | words(passage.body))
            score = float(len(shared) + len(shared & heading))
            if score and (passage.unit_id not in best or score > best[passage.unit_id].score):
                best[passage.unit_id] = Found(passage, act.id, act.title, score)
        return sorted(best.values(), key=lambda f: -f.score)[:limit]


_ACT_COLUMNS = (
    "id, title, cite_as, aliases, act_number, year, status, in_force_from, repealed_on, "
    "source, is_sample"
)
_PROVISION_FIELDS = (
    "id",
    "kind",
    "number",
    "heading",
    "text",
    "pdf_page",
    "status",
    "missing_change",
)


def _build_tree(rows: Sequence[Row], root_parent: str | None) -> tuple[Provision, ...]:
    """Turns rows in reading order back into nested provisions."""
    by_parent: dict[str | None, list[Row]] = defaultdict(list)
    for row in rows:
        by_parent[row["parent_id"]].append(row)

    def build(row: Row) -> Provision:
        return Provision(
            **{field: row[field] for field in _PROVISION_FIELDS},
            amendment_notes=tuple(row["amendment_notes"]),
            children=tuple(build(child) for child in by_parent[row["id"]]),
        )

    return tuple(build(row) for row in by_parent[root_parent])


class PostgresStore:
    data_source = DataSource.DATABASE

    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def _rows(self, query: str, params: Row | None = None) -> list[Row]:
        with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cursor:
            rows: list[Row] = cursor.execute(query, params).fetchall()
            return rows

    def acts(self) -> list[ActSummary]:
        rows = self._rows(
            """
            select id, title, cite_as, aliases, year, status, is_sample, units
            from acts order by title
            """
        )
        return [ActSummary(**row) for row in rows]

    def skeleton(self, act_id: str) -> Act | None:
        acts = self._rows(f"select {_ACT_COLUMNS} from acts where id = %(id)s", {"id": act_id})
        if not acts:
            return None
        rows = self._rows(
            """
            with recursive outline as (
                select * from provisions where act_id = %(id)s and parent_id is null
                union all
                select p.* from provisions p
                join outline o on p.parent_id = o.id
                where o.kind <> all(%(units)s)
            )
            select id, parent_id, kind, number, heading, pdf_page, status, missing_change,
                   case when kind = any(%(units)s) and coalesce(heading, '') = ''
                        then left(text, %(length)s) else '' end as text,
                   '{}'::text[] as amendment_notes
            from outline order by position
            """,
            {"id": act_id, "units": sorted(UNITS), "length": SKELETON_TEXT_LENGTH},
        )
        return Act(**acts[0], provisions=_build_tree(rows, None))

    def provision(self, provision_id: str) -> Provision | None:
        rows = self._rows(
            """
            with recursive subtree as (
                select * from provisions where id = %(id)s
                union all
                select p.* from provisions p join subtree s on p.parent_id = s.id
            )
            select * from subtree order by position
            """,
            {"id": provision_id},
        )
        return _build_tree(rows, rows[0]["parent_id"])[0] if rows else None

    def mappings(self, provision_id: str) -> list[Mapping]:
        rows = self._rows(
            """
            select old_id, new_id, relation, note, source_url from mappings
            where old_id = %(id)s or starts_with(old_id, %(id)s || '/')
               or new_id = %(id)s or starts_with(new_id, %(id)s || '/')
            order by id
            """,
            {"id": provision_id},
        )
        return [Mapping(**row) for row in rows]

    def units(self, unit: NamedUnit) -> list[Found]:
        rows = self._rows(
            """
            select s.unit_id, s.position, s.label, s.heading, s.body,
                   s.act_id, a.title as act_title, 1.0::float as score
            from provisions p
            join passages s on s.unit_id = p.id and s.position = 0
            join acts a on a.id = p.act_id
            where p.act_id = %(act_id)s and lower(p.number) = lower(%(number)s)
              and p.kind = any(%(kinds)s)
              and (%(order)s::text is null or strpos(s.label, 'Order ' || %(order)s || ', ') > 0)
            order by p.position
            """,
            {
                "act_id": unit.act_id,
                "number": unit.number,
                "kinds": [unit.kind] if unit.kind else sorted(UNITS),
                "order": unit.order,
            },
        )
        return [_found(row) for row in rows]

    def enclosing_unit(self, provision_id: str) -> list[Found]:
        parts = provision_id.split("/")
        rows = self._rows(
            """
            select s.unit_id, s.position, s.label, s.heading, s.body,
                   s.act_id, a.title as act_title, 1.0::float as score
            from passages s join acts a on a.id = s.act_id
            where s.position = 0 and s.unit_id = any(%(ids)s)
            """,
            {"ids": ["/".join(parts[:end]) for end in range(2, len(parts) + 1)]},
        )
        return [_found(row) for row in rows]

    def keyword_search(self, query: str, act_ids: Sequence[str], limit: int) -> list[Found]:
        rows = self._rows(
            _KEYWORD_SEARCH,
            {
                "query": query,
                "act_ids": list(act_ids),
                "repealed": ActStatus.REPEALED,
                "limit": limit,
            },
        )
        return [_found(row) for row in rows]

    def meaning_is_ready(self) -> bool:
        return bool(self._rows("select ready from meaning")[0]["ready"])

    def nearest(self, numbers: str, act_ids: Sequence[str], limit: int) -> list[Found]:
        """The sections with the passages closest to a question's vector."""
        rows = self._rows(
            _NEAREST,
            {
                "numbers": numbers,
                "act_ids": list(act_ids),
                "repealed": ActStatus.REPEALED,
                "shortlist": SHORTLIST,
                "limit": limit,
            },
        )
        return [_found(row) for row in rows]


SHORTLIST = 200
_NEAREST = """
with question as (
    select %(numbers)s::halfvec as numbers, binary_quantize(%(numbers)s::halfvec) as signs
), shortlist as (
    select s.unit_id, s.position, s.text_id, a.title as act_title
    from question q, signs s join acts a on a.id = s.act_id
    where case when cardinality(%(act_ids)s::text[]) > 0
               then s.act_id = any(%(act_ids)s) else a.status <> %(repealed)s end
    order by s.signs <~> q.signs limit %(shortlist)s
), scored as (
    select p.*, l.act_title, 1 - (v.numbers <=> q.numbers) as score
    from question q, shortlist l
    join vectors v on v.text_id = l.text_id
    join passages p on p.unit_id = l.unit_id and p.position = l.position
), ranked as (
    select *, row_number() over by_score as place,
           array_agg(body) over (by_score rows between 1 following and 2 following) as also
    from scored window by_score as (partition by unit_id order by score desc, position)
)
select * from ranked where place = 1 order by score desc, unit_id limit %(limit)s
"""

# Each query word that a passage contains adds its rarity times how prominent it is there, with
# headings counting most. Words found in over a tenth of all passages are only used when there
# is nothing better: they are slow to look up and say little.
_KEYWORD_SEARCH = """
with total as (
    select count(*)::float as size from passages
), query_words as (
    select q.lexeme, coalesce(w.passages, 0) as passages
    from unnest(to_tsvector('english', %(query)s)) q
    left join words w on w.word = q.lexeme
), useful as (
    select lexeme, quote_literal(lexeme)::tsquery as query,
           ln(1 + total.size / (passages + 0.5)) as rarity
    from query_words, total
    where passages > 0 and (
        passages < greatest(total.size / 10, 50)
        or passages = (select min(passages) from query_words where passages > 0)
    )
), any_word as (
    select string_agg(query::text, ' | ')::tsquery as query from useful
), scored as (
    select s.unit_id, s.position, s.label, s.heading, s.body, s.act_id, a.title as act_title,
           (select sum(u.rarity * ts_rank(s.words, u.query)) from useful u) as score
    from any_word
    join passages s on s.words @@ any_word.query
    join acts a on a.id = s.act_id
    where case when cardinality(%(act_ids)s::text[]) > 0
               then s.act_id = any(%(act_ids)s) else a.status <> %(repealed)s end
), ranked as (
    select *, row_number() over by_score as place,
           array_agg(body) over (by_score rows between 1 following and 2 following) as also
    from scored window by_score as (partition by unit_id order by score desc, position)
)
select * from ranked where place = 1 order by score desc, unit_id limit %(limit)s
"""


def _found(row: Row) -> Found:
    fields = ("unit_id", "position", "label", "heading", "body")
    passage = Passage(**{field: row[field] for field in fields})
    also = tuple(row.get("also") or ())
    return Found(passage, row["act_id"], row["act_title"], row["score"], also)


def save_act(pool: Pool, act: Act) -> None:
    """Loads an Act, replacing any earlier version of it, in one transaction."""
    rows: list[tuple[Any, ...]] = []

    def flatten(provision: Provision, parent_id: str | None) -> None:
        rows.append(
            (
                provision.id,
                act.id,
                parent_id,
                len(rows),
                provision.kind,
                provision.number,
                provision.heading,
                provision.text,
                provision.pdf_page,
                provision.status,
                list(provision.amendment_notes),
                provision.missing_change,
            )
        )
        for child in provision.children:
            flatten(child, provision.id)

    for top_level in act.provisions:
        flatten(top_level, None)

    with pool.connection() as conn, conn.cursor() as cursor:
        cursor.execute("delete from acts where id = %s", (act.id,))
        cursor.execute(
            f"insert into acts ({_ACT_COLUMNS}, units, loaded_from) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                act.id,
                act.title,
                act.cite_as,
                list(act.aliases),
                act.act_number,
                act.year,
                act.status,
                act.in_force_from,
                act.repealed_on,
                Jsonb(act.source.model_dump(mode="json")),
                act.is_sample,
                summarise(act).units,
                _origin(act),
            ),
        )
        cursor.executemany(
            "insert into provisions (id, act_id, parent_id, position, kind, number, heading, "
            "text, pdf_page, status, amendment_notes, missing_change) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            rows,
        )
        cursor.executemany(
            "insert into passages (unit_id, position, act_id, label, heading, body, text_id) "
            "values (%s, %s, %s, %s, %s, %s, %s)",
            [
                (
                    p.unit_id,
                    p.position,
                    act.id,
                    p.label,
                    p.heading,
                    p.body,
                    uuid5(TEXTS, "\0".join([act.title, p.heading or "", p.body])),
                )
                for p in passages(act)
            ],
        )
        cursor.execute(
            """
            insert into signs
            select p.unit_id, p.position, p.act_id, p.text_id, binary_quantize(v.numbers)
            from passages p join vectors v on v.text_id = p.text_id
            where p.act_id = %s
            """,
            (act.id,),
        )


def _origin(act: Act) -> str:
    return sha256(f"{LAYOUT} {act.model_dump_json()}".encode()).hexdigest()


def loaded_acts(pool: Pool) -> dict[str, str | None]:
    with pool.connection() as conn:
        return dict(conn.execute("select id, loaded_from from acts").fetchall())


def save_changed(pool: Pool, acts: Iterable[Act]) -> int:
    """Loads the Acts that differ from what is in the database. Returns how many did."""
    before = loaded_acts(pool)
    changed = [act for act in acts if before.get(act.id) != _origin(act)]
    for number, act in enumerate(changed, 1):
        save_act(pool, act)
        if number % SAVED_BETWEEN_CLEANING == 0:
            _reuse_space(pool)
    return len(changed)


def database_bytes(pool: Pool) -> int:
    with pool.connection() as conn:
        row = conn.execute("select pg_database_size(current_database())").fetchone()
        return int(row[0]) if row else 0


def _reuse_space(pool: Pool) -> None:
    """Frees the room of replaced rows. Without this, a full load could outgrow the free
    database before Postgres cleans up by itself."""
    with pool.connection() as conn:
        conn.autocommit = True
        try:
            conn.execute("vacuum provisions, passages, signs")
        finally:
            conn.autocommit = False


def count_words(pool: Pool) -> None:
    """Counts the passages that contain each word. Run it after loading Acts."""
    with pool.connection() as conn, conn.cursor() as cursor:
        cursor.execute("delete from words")
        cursor.execute(
            "insert into words select word, ndoc from ts_stat('select words from passages')"
        )


def save_mappings(pool: Pool, mappings: Iterable[Mapping]) -> None:
    """Replaces every mapping."""
    with pool.connection() as conn, conn.cursor() as cursor:
        cursor.execute("delete from mappings")
        cursor.executemany(
            "insert into mappings (old_id, new_id, relation, note, source_url) "
            "values (%s, %s, %s, %s, %s)",
            [(m.old_id, m.new_id, m.relation, m.note, str(m.source_url)) for m in mappings],
        )
