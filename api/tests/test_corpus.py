from pathlib import Path

import pytest

from pramaan.corpus.build import MISSING_CHANGES, Correction, correct
from pramaan.corpus.mappings import Sections, says_the_same
from pramaan.corpus.pages import MARK_CLOSE, MARK_OPEN, Char, Document, Line
from pramaan.corpus.tables import Cell, Row, Table, _grids, _Rule, _with_fraction
from pramaan.corpus.titled import rearrange
from pramaan.corpus.tree import parse_act
from pramaan.law import Act, ContentsEntry, Provision, ProvisionKind, ProvisionStatus

ACT = "invented-boats-1950"

# Invented text in the layout that India Code uses.
CONTENTS = """
ARRANGEMENT OF SECTIONS
=CHAPTER I
=PRELIMINARY
1. Short title.
2. Definitions.
=CHAPTER IIA
=PENALTIES
3. [Omitted.].
3A. Penalty for a leaking
boat.
"""
BODY = """
An Act to regulate boats.
BE it enacted as follows:—
=CHAPTER I
=PRELIMINARY
*1. Short title.—(1) This Act may be called the Boats Act, 1950.
(2) It extends to every river
and lake.
*2. Definitions.—In this Act,—
(g) “boat” includes—
(i) a raft; and
(ii) a canoe;
(h) “river” means a river [listed or not];
(i) “lake” means a lake.
=CHAPTER IIA
=PENALTIES
*3. [Licences.] Omitted by the Boats (Amendment) Act, 1960, s. 2.
*3A. Penalty for a leaking boat.—(1) Whoever sails a leaking boat shall pay {1}[ten rupees]:
Provided that no penalty is due
from a child.
Explanation.—A wet boat is not a leaking boat.
Illustrations
(a) A sails a boat with a hole. A must pay.
(b) B sails in the rain. B need not pay.
(2) The Court may waive the penalty.
=THE FIRST SCHEDULE
The Ganga.
=STATEMENT OF OBJECTS AND REASONS
Boats sink too often.
"""


def lines(text: str, page: int) -> list[Line]:
    marked = text.strip().replace("{", MARK_OPEN).replace("}", MARK_CLOSE)
    return [
        Line(page, raw.lstrip("=*"), bold=raw[0] == "*", centered=raw[0] == "=")
        for raw in marked.splitlines()
    ]


def parsed() -> dict[str, Provision]:
    document = Document(
        tuple(lines(CONTENTS, 1) + lines(BODY, 2)),
        {(2, "1"): "Subs. by Act 9 of 1960, s. 3, for “five rupees”."},
    )
    entries, provisions = parse_act(document, ACT)
    assert [e.number for e in entries] == ["1", "2", "3", "3A"]
    assert entries[-1].heading == "Penalty for a leaking boat"
    return {p.id.removeprefix(f"{ACT}/"): p for top in provisions for p in top.walk()}


def test_provisions_get_the_ids_a_lawyer_would_expect() -> None:
    assert list(parsed()) == [
        "preamble",
        "ch1",
        "s1",
        "s1/1",
        "s1/2",
        "s2",
        "s2/g",
        "s2/g/i",
        "s2/g/ii",
        "s2/h",
        "s2/i",
        "ch2a",
        "s3",
        "s3a",
        "s3a/1",
        "s3a/1/proviso-1",
        "s3a/1/explanation-1",
        "s3a/1/illustration-a",
        "s3a/1/illustration-b",
        "s3a/2",
        "sch1",
    ]


def test_each_provision_keeps_only_its_own_words() -> None:
    act = parsed()
    assert act["s1/2"].text == "It extends to every river and lake."
    assert act["s2"].heading == "Definitions"
    assert act["s2"].text == "In this Act,—"
    assert act["s3a/1/proviso-1"].text == "Provided that no penalty is due from a child."
    assert act["ch2a"].heading == "PENALTIES"
    assert act["sch1"].text == "The Ganga."


def test_amendments_leave_the_text_and_become_notes() -> None:
    act = parsed()
    assert act["s3a/1"].text == "Whoever sails a leaking boat shall pay ten rupees:"
    assert act["s3a/1"].amendment_notes == ("Subs. by Act 9 of 1960, s. 3, for “five rupees”.",)
    assert "[listed or not]" in act["s2/h"].text


def test_an_omitted_section_is_kept_and_marked() -> None:
    section = parsed()["s3"]
    assert section.status is ProvisionStatus.OMITTED
    assert section.heading == "Licences"
    assert section.text.startswith("Omitted by the Boats")


FERRIES = """
ARRANGEMENT OF SECTIONS
1. Short title.
2. The Ferry Board.
Side note.
3. Fares.
"""


def ferries(
    section_2: str, section_3: str = "*3. Fares.—A ferry may charge a fare."
) -> dict[str, Provision]:
    body = f"""
An Act to regulate ferries.
*1. Short title.—This Act may be called the Ferries Act, 1951.
{section_2.strip()}
{section_3}
"""
    document = Document(tuple(lines(FERRIES, 1) + lines(body, 2)), {})
    _, provisions = parse_act(document, "ferries-1951")
    return {p.id.removeprefix("ferries-1951/"): p for top in provisions for p in top.walk()}


@pytest.mark.parametrize("title", ["=STATE AMENDMENT", "*STATE AMENEDMENT", "*Orissa"])
def test_state_amendments_are_left_out(title: str) -> None:
    act = ferries(f"""
*2. The Ferry Board.—There shall be a Board.
{title}
*Amendment of section 2.—After section 2 the following section shall be inserted, namely:—
*2A. Lanterns.—A ferry shall carry a lantern.
""")
    assert list(act) == ["preamble", "s1", "s2", "s3"]
    assert act["s2"].text == "There shall be a Board."


def test_a_side_note_inside_a_section_does_not_end_it() -> None:
    act = ferries("""
*2. The Ferry Board.—There shall be a Board.
*Side note.—The Board shall meet twice a year.
""")
    assert act["s2"].text.endswith("The Board shall meet twice a year.")


def test_a_misprinted_number_is_corrected_from_the_heading() -> None:
    act = ferries("*2. The Ferry Board.—There shall be a Board.", "8. Fares.—Fares are free.")
    assert act["s3"].text == "Fares are free."


def test_corrections_repair_the_printed_contents() -> None:
    def entry(number: str, heading: str) -> ContentsEntry:
        return ContentsEntry(number=number, heading=heading)

    printed = (entry("1", "Title"), entry("1", "Fares"), entry("4", "Boats"), entry("4", "Boat"))
    fixed = correct(
        printed,
        (
            Correction(number="2", heading="Fares", printed_as="1", reason="Misprint."),
            Correction(number="3", heading="Tolls", after="2", reason="Left out."),
            Correction(number="4", heading="Boat", remove=True, reason="Listed twice."),
        ),
    )
    assert [e.number for e in fixed] == ["1", "2", "3", "4"]
    assert fixed[-1].heading == "Boats"


@pytest.mark.parametrize(
    ("after", "same"),
    [
        ("Whoever steals, under section 9 of the Sanhita, shall be jailed for three years.", True),
        ("Whoever steals, under section 5 of the Code, shall be jailed for five years.", False),
        ("Whoever steals shall be jailed for three years and shall also pay a large fine.", False),
    ],
)
def test_a_link_is_the_same_only_if_the_words_are(after: str, same: bool) -> None:
    before = "Whoever steals, under section 5 of the Code, shall be jailed for three years."
    assert says_the_same(before, after) is same


def test_a_table_cell_becomes_ids_that_exist() -> None:
    parts = {f"x-1900/{path}" for path in ("s376", "s376/1", "s376/2", "s29a", "s30", "s31", "s32")}
    act = Sections("x-1900", {i: Provision.model_construct(id=i) for i in parts})
    assert act.find("376(1) & 376(2)") == ["x-1900/s376/1", "x-1900/s376/2"]
    assert act.find("376 (1)/(2)") == ["x-1900/s376/1", "x-1900/s376/2"]
    assert act.find("29A, 30 to 32") == ["x-1900/s29a", "x-1900/s30", "x-1900/s31", "x-1900/s32"]
    assert act.find("376(9)") == ["x-1900/s376"]


def section(body: str) -> list[str]:
    """The ids inside section 2 of an Act with the given section."""
    text = CONTENTS.split("=CHAPTER IIA")[0].replace("Definitions", "Boats")
    document = Document(tuple(lines(text, 1) + lines("*1. Short title.—Boats.\n" + body, 2)), {})
    _, provisions = parse_act(document, ACT)
    base = f"{ACT}/s2"
    return [
        p.id.removeprefix(base)
        for top in provisions
        for p in top.walk()
        if p.id.startswith(f"{base}/")
    ]


@pytest.mark.parametrize(
    ("body", "ids"),
    [
        (
            "*2. Boats.—A boat may sail if—\n(a) it floats, and—\n(i) is dry; or\n"
            "(ii) is safe because—\n(a) it is new; or\n(b) it was mended; or\n(b) it is a raft.",
            ["/a", "/a/i", "/a/ii", "/a/ii/a", "/a/ii/b", "/b"],
        ),
        (
            "*2. Boats.—The penalties are—\n(a) prison, namely:—\n(1) hard;\n(2) simple;\n"
            "(b) a fine.",
            ["/a", "/a/1", "/a/2", "/b"],
        ),
        (
            "*2. Boats.—(1) Whoever—\n(i) sinks a boat; or\n(ii) burns it,\npays a fine:\n"
            "Provided that no fine is due if—\n(i) old; or\n(ii) it was empty; or\n"
            "(iii) nobody saw.\n(2) The fine is ten rupees.",
            ["/1", "/1/i", "/1/ii", "/1/proviso-1", "/2"],
        ),
    ],
)
def test_lists_inside_lists_nest_the_way_they_are_printed(body: str, ids: list[str]) -> None:
    assert section(body) == ids


def test_words_that_the_pdf_runs_together_are_separated() -> None:
    act = ferries("*2. The Ferry Board.—The Board shall pay thecheque withinthree months.")
    assert act["s2"].text == "The Board shall pay the cheque within three months."


CONSTITUTION = """
CONTENTS
PREAMBLE
=PART I
=THE UNION
ARTICLES
1. Name of the Union.
2. Freedoms.
=SEVENTH SCHEDULE
"""
CONSTITUTION_BODY = """
WE, THE SAILORS, give ourselves this constitution.
=PART I
=THE UNION
=General
*1. Name of the Union.—The Union is a fleet.
*2. Freedoms.—(1) All sailors have the right—
(a) to sail; and
(b) to swim.
=*SEVENTH SCHEDULE
=(Article 2)
=*List I—Union List
1. Boats.
2. Oars.
=*List II—State List
1. Rivers.
{1}[2* * * * *]
3. Lakes.
"""


def test_the_constitution_has_articles_and_numbered_lists() -> None:
    lines_read = [
        Line(x.page, x.text.lstrip("=*"), x.bold or x.text.startswith("*"), x.centered)
        for x in lines(CONSTITUTION, 1) + lines(CONSTITUTION_BODY, 2)
    ]
    _, provisions = parse_act(Document(tuple(lines_read), {}), "sailors-1950")
    act = {p.id.removeprefix("sailors-1950/"): p for top in provisions for p in top.walk()}
    assert act["art2/1/b"].text == "to swim."
    assert act["art2/1/b"].kind is ProvisionKind.SUBCLAUSE
    assert act["heading-1"].heading == "General"
    assert act["sch7/list1/2"].text == "Oars."
    assert act["sch7/list2/2"].status is ProvisionStatus.OMITTED
    assert act["sch7/list2/3"].text == "Lakes."


def table(page: int, *rows: str) -> Table:
    cells = [[Cell(i, [text]) for i, text in enumerate(row.split("|"))] for row in rows]
    return Table(page, 0, [0, 10, 20, 30], [Row(row) for row in cells])


def test_a_table_goes_on_over_the_page() -> None:
    first = table(1, "Sl. No.|Boat|Fee", "1.|Raft|Ten", "2.|A canoe, or any")
    assert first.absorb(table(2, "Sl. No.|Boat|Fee", "|other boat|Five", "3.|Ship|Nil"))
    assert first.text() == (
        "Sl. No. | Boat | Fee || 1. | Raft | Ten || 2. | A canoe, or any other boat | Five"
        " || 3. | Ship | Nil"
    )


def test_an_empty_row_after_the_repeated_header_is_skipped() -> None:
    first = table(1, "Sl. No.|Boat|Fee", "1.|Raft, or")
    assert first.absorb(table(2, "Sl. No.|Boat|Fee", "||", "|a canoe|Ten"))
    assert first.text() == "Sl. No. | Boat | Fee || 1. | Raft, or a canoe | Ten"


def test_a_table_close_to_the_edge_of_its_cell_stays_a_table() -> None:
    def box(left: float, right: float, bottom: float, top: float) -> tuple[list[_Rule], ...]:
        across = [_Rule(y, left, right) for y in (bottom, top)]
        return across, [_Rule(x, bottom, top) for x in (left, right)]

    outer, inner = box(0, 100, 0, 100), box(5, 98.5, 5, 95)
    grids = list(_grids(outer[0] + inner[0], outer[1] + inner[1]))
    assert sorted(grid.xs for grid in grids) == [[0, 100], [5, 98.5]]


def test_an_underlined_less_than_sign_is_read_as_at_most() -> None:
    signs = [Char(text, 10, False, x, x + 6, 50) for x, text in ((0, "<"), (6, " "), (12, "5"))]
    read = _with_fraction(signs, _Rule(49, 0, 9), 200)
    assert "".join(char.text for char in read) == "\u2264 5"


def test_the_income_tax_layout_is_read() -> None:
    parts = [
        *lines(
            """
*=CHAPTER I
*=PRELIMINARY
*Charge of tax.
*1. (1) Every boat, and every sub-
section of a fleet, pays the bro-
ken fee.
(2) A sub-section is a group, and a broken boat pays as below:—
(a) at the rate in column C.
""",
            1,
        ),
        table(1, "Sl. No.|Boat|Fee", "1.|Raft|` 10"),
        *lines("Note 1.—Rafts are boats.\n*=SCHEDULE I\n*=FREE BOATS", 2),
        table(2, "Sl. No.|Boat|Until", "1.|Canoes|1950", "2.|Ships|1960"),
        *lines("Note 1.—A canoe has no sail.", 2),
    ]
    document = Document(rearrange(parts), {}, titled=True)
    contents, provisions = parse_act(document, "invented-fleet-1950")
    found = {p.id.partition("/")[2]: p for top in provisions for p in top.walk()}
    assert contents == (ContentsEntry(number="1", heading="Charge of tax"),)
    assert (
        found["s1/1"].text == "Every boat, and every sub-section of a fleet, pays the broken fee."
    )
    assert found["s1/2/table-1"].text == "Sl. No. | Boat | Fee || 1. | Raft | ₹ 10"
    assert found["s1/2/note-1"].text == "Rafts are boats."
    assert found["sch1/2"].text == "Ships | 1960"
    assert found["sch1/note-1"].text == "A canoe has no sail."


def test_every_warning_is_on_a_provision_that_exists() -> None:
    acts = Path(__file__).parents[2] / "acts"
    warned = {
        provision.id: provision.missing_change
        for act_id in {provision_id.partition("/")[0] for provision_id in MISSING_CHANGES}
        for provision in Act.model_validate_json(
            (acts / f"{act_id}.json").read_text("utf-8")
        ).walk()
        if provision.missing_change
    }
    assert warned == MISSING_CHANGES
