import json

import pytest

from pramaan.answering import answer
from pramaan.contract import AnswerStatus
from pramaan.law import Act, Provision
from pramaan.models import Reply
from pramaan.passages import MAX_LENGTH, passages
from pramaan.store import MemoryStore, Pool, PostgresStore, Store, count_words, save_act

HEADER = "No. | Goods | Charge"
ROWS = [f"{n}. | Article number {n} of the common kind | {n} rupees" for n in range(1, 200)]
ROWS[149] = "150. | Illuminated almanac with a cloth cover | 750 rupees"
LONG_ROW = "200. | " + "handwritten palm leaf manuscripts, " * 60 + "| 900 rupees"
CHANGE = "A 2026 Act changed this. The text here is from before that change."


def _with_table(sample: MemoryStore) -> Act:
    act = next(a for a in sample._acts.values() if a.id == "sample-libraries-2024")
    base = f"{act.id}/sch9"
    table = Provision(
        id=f"{base}/1/table-1",
        kind="table",
        text=" || ".join([HEADER, *ROWS, LONG_ROW]),
        pdf_page=9,
    )
    entry = Provision(
        id=f"{base}/1", kind="entry", number="1", text="Charges:", pdf_page=9, children=(table,)
    )
    schedule = Provision(
        id=base,
        kind="schedule",
        number="9",
        pdf_page=9,
        missing_change=CHANGE,
        children=(entry,),
    )
    return act.model_copy(update={"provisions": (*act.provisions, schedule)})


@pytest.fixture(params=["memory", "postgres"])
def tables(request: pytest.FixtureRequest, sample: MemoryStore) -> Store:
    act = _with_table(sample)
    if request.param == "memory":
        return MemoryStore([act])
    pool: Pool = request.getfixturevalue("pool")
    save_act(pool, act)
    count_words(pool)
    return PostgresStore(pool)


def test_tables_are_cut_between_rows_under_a_repeated_header(sample: MemoryStore) -> None:
    cut = [p.body for p in passages(_with_table(sample)) if "sch9" in p.unit_id][1:]
    assert len(cut) > 5
    assert all(body.startswith(f"{HEADER}\n") and len(body) <= MAX_LENGTH for body in cut)
    lines = [line for body in cut for line in body.splitlines()[1:]]
    assert lines[: len(ROWS)] == ROWS
    assert " ".join(lines[len(ROWS) :]).split() == LONG_ROW.split()


class Quoting:
    def complete(self, system: str, user: str, schema: dict[str, object]) -> Reply:
        self.prompt = user
        claim = {"text": "x", "quotes": [{"line": "1.2", "quote": ROWS[149]}]}
        return Reply(text=json.dumps({"claims": [claim]}), model="quoting")


def test_the_model_reads_the_rows_that_matched_and_the_reader_is_warned(tables: Store) -> None:
    model = Quoting()
    result = answer(tables, model, "What is the charge for an illuminated almanac?")
    assert HEADER in model.prompt
    assert ROWS[149] in model.prompt
    assert model.prompt.count("of the common kind") < len(ROWS) * 2 / 3
    assert result.status == AnswerStatus.ANSWERED
    assert result.claims[0].citations[0].missing_change == CHANGE


def test_several_matching_parts_of_a_long_table_are_read(tables: Store) -> None:
    if isinstance(tables, MemoryStore):
        pytest.skip("The sample store keeps one passage of each section.")
    model = Quoting()
    answer(tables, model, "handwritten manuscripts, or an illuminated almanac")
    assert ROWS[149] in model.prompt
    assert "900 rupees" in model.prompt


def test_a_named_section_is_read_where_it_matches(tables: Store) -> None:
    model = Quoting()
    answer(tables, model, "SLLA Schedule 9 entry 1 charge for an illuminated almanac")
    assert ROWS[149] in model.prompt
