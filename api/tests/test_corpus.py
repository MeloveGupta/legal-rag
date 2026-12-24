import pytest

from pramaan.corpus.build import Correction, correct
from pramaan.corpus.mappings import Sections, says_the_same
from pramaan.corpus.pages import MARK_CLOSE, MARK_OPEN, Document, Line
from pramaan.corpus.tree import parse_act
from pramaan.law import ContentsEntry, Provision, ProvisionStatus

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
