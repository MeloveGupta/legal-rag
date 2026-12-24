"""Where the API reads the law from: Postgres, or Acts held in memory."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from importlib import resources
from typing import Any, Protocol

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import TypeAdapter

from pramaan.contract import ActSummary, DataSource
from pramaan.law import UNITS, Act, Mapping, Provision

Pool = ConnectionPool[Any]
Row = dict[str, Any]
SKELETON_TEXT_LENGTH = 200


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


_ACT_COLUMNS = (
    "id, title, cite_as, aliases, act_number, year, status, in_force_from, repealed_on, "
    "source, is_sample"
)
_PROVISION_FIELDS = ("id", "kind", "number", "heading", "text", "pdf_page", "status")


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
            select a.id, a.title, a.cite_as, a.aliases, a.year, a.status, a.is_sample,
                   count(p.id) filter (where p.kind = any(%(units)s)) as units
            from acts a left join provisions p on p.act_id = a.id
            group by a.id order by a.title
            """,
            {"units": sorted(UNITS)},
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
            select id, parent_id, kind, number, heading, pdf_page, status,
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
            )
        )
        for child in provision.children:
            flatten(child, provision.id)

    for top_level in act.provisions:
        flatten(top_level, None)

    with pool.connection() as conn, conn.cursor() as cursor:
        cursor.execute("delete from acts where id = %s", (act.id,))
        cursor.execute(
            f"insert into acts ({_ACT_COLUMNS}) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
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
            ),
        )
        cursor.executemany(
            "insert into provisions (id, act_id, parent_id, position, kind, number, heading, "
            "text, pdf_page, status, amendment_notes) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            rows,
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
