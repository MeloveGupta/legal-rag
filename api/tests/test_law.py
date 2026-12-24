import pytest
from pydantic import ValidationError

from pramaan.checks import find_problems
from pramaan.law import Act, Mapping, Provision, citation_label
from pramaan.questions import EvalQuestion
from pramaan.store import MemoryStore

ACT = "sample-libraries-2024"


@pytest.fixture
def act(sample: MemoryStore) -> Act:
    return sample._acts[ACT]


def rebuilt(act: Act, **changes: object) -> Act:
    return Act.model_validate({**act.model_dump(), **changes})


def test_sample_acts_pass_the_checks(sample: MemoryStore) -> None:
    for act in sample._acts.values():
        assert find_problems(act) == []


def test_a_section_missing_from_the_parse_is_reported(act: Act) -> None:
    contents = [*act.printed_contents, {"number": "8", "heading": "Lost section"}]
    problems = find_problems(rebuilt(act, printed_contents=contents))
    assert problems == ["8 is in the printed contents but was not parsed."]


def test_a_footnote_parsed_as_a_section_is_reported(act: Act) -> None:
    contents = act.printed_contents[:-1]
    problems = find_problems(rebuilt(act, printed_contents=contents))
    assert problems == ["7 was parsed but is not in the printed contents."]


def test_sections_out_of_order_are_reported(act: Act) -> None:
    contents = tuple(reversed(act.printed_contents))
    problems = find_problems(rebuilt(act, printed_contents=contents))
    assert problems == ["Sections are not in the order of the printed contents."]


def test_a_section_without_text_is_reported_unless_omitted(act: Act) -> None:
    empty = {"id": f"{ACT}/s7", "kind": "section", "number": "7", "pdf_page": 1}
    contents = [{"number": "7", "heading": "Appeals"}]
    broken = rebuilt(act, provisions=[empty], printed_contents=contents)
    assert find_problems(broken) == [f"{ACT}/s7 has no text."]
    omitted = rebuilt(act, provisions=[{**empty, "status": "omitted"}], printed_contents=contents)
    assert find_problems(omitted) == []


def test_duplicate_ids_are_rejected(act: Act) -> None:
    with pytest.raises(ValidationError, match="appears twice"):
        rebuilt(act, provisions=[act.provisions[0], act.provisions[0]])


def test_a_clause_must_sit_under_its_section(act: Act) -> None:
    section = {
        "id": f"{ACT}/s1",
        "kind": "section",
        "number": "1",
        "pdf_page": 1,
        "children": [{"id": f"{ACT}/s2/a", "kind": "clause", "number": "a", "pdf_page": 1}],
    }
    with pytest.raises(ValidationError, match="is not under"):
        rebuilt(act, provisions=[section])


def _path(*steps: tuple[str, str, str | None]) -> tuple[Provision, ...]:
    return tuple(
        Provision.model_validate({"id": f"{ACT}/{id_}", "kind": kind, "number": n, "pdf_page": 1})
        for id_, kind, n in steps
    )


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (_path(("ch6", "chapter", "VI"), ("s103", "section", "103")), "BNS s. 103"),
        (
            _path(
                ("s103", "section", "103"),
                ("s103/1", "subsection", "1"),
                ("s103/1/a", "clause", "a"),
                ("s103/1/a/proviso-1", "proviso", None),
            ),
            "BNS s. 103(1)(a), proviso",
        ),
        (
            _path(
                ("sch1", "schedule", "1"), ("sch1/o21", "order", "XXI"), ("sch1/r5", "rule", "5")
            ),
            "BNS Schedule 1, Order XXI, r. 5",
        ),
        (_path(("ch6", "chapter", "VI")), "BNS Chapter VI"),
        (
            _path(
                ("sch1", "schedule", "1"), ("sch1/part2", "part", "II"), ("sch1/3", "entry", "3")
            ),
            "BNS Schedule 1, Part II, entry 3",
        ),
    ],
)
def test_citation_labels(path: tuple[Provision, ...], expected: str) -> None:
    assert citation_label("BNS", path) == expected


def test_a_list_in_a_schedule_is_named() -> None:
    schedule, union_list, entry = _path(
        ("sch7", "schedule", "7"), ("sch7/list1", "part", "I"), ("sch7/list1/97", "entry", "97")
    )
    union_list = union_list.model_copy(update={"heading": "List I\u2014Union List"})
    label = citation_label("Constitution", (schedule, union_list, entry))
    assert label == "Constitution Schedule 7, List I, entry 97"


def test_a_dropped_section_has_no_successor() -> None:
    with pytest.raises(ValidationError, match="do not fit"):
        Mapping.model_validate(
            {
                "old_id": f"{ACT}/s1",
                "new_id": f"{ACT}/s2",
                "relation": "dropped",
                "source_url": "https://example.com",
            }
        )


@pytest.mark.parametrize(
    ("kind", "needs", "valid"),
    [
        ("lookup", [[f"{ACT}/s1"]], True),
        ("lookup", [], False),
        ("lookup", [[]], False),
        ("near_miss", [], True),
        ("near_miss", [[f"{ACT}/s1"]], False),
    ],
)
def test_only_refusals_need_no_provisions(kind: str, needs: list[list[str]], valid: bool) -> None:
    question = {
        "id": "q0001",
        "question": "?",
        "kind": kind,
        "split": "tuning",
        "needs": needs,
        "reference_answer": "x",
    }
    if valid:
        EvalQuestion.model_validate(question)
    else:
        with pytest.raises(ValidationError):
            EvalQuestion.model_validate(question)
