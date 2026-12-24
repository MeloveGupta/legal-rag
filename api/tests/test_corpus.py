from pramaan.corpus.pages import MARK_CLOSE, MARK_OPEN, Document, Line
from pramaan.corpus.tree import parse_act
from pramaan.law import Provision, ProvisionStatus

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
        "s3a/illustration-a",
        "s3a/illustration-b",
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
