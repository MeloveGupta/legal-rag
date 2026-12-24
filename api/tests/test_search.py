import pytest
from fastapi.testclient import TestClient

from pramaan.app import create_app
from pramaan.contract import ActSummary
from pramaan.law import ActStatus
from pramaan.passages import MAX_LENGTH, passages
from pramaan.references import find_references
from pramaan.search import search
from pramaan.store import MemoryStore, Store

NEW = "sample-libraries-2024"
OLD = "sample-libraries-1951"


def _act(id_: str, title: str, cite_as: str, *aliases: str, repealed: bool = False) -> ActSummary:
    return ActSummary(
        id=id_,
        title=title,
        cite_as=cite_as,
        aliases=aliases,
        year=int(id_[-4:]),
        status=ActStatus.REPEALED if repealed else ActStatus.IN_FORCE,
        units=1,
        is_sample=False,
    )


ACTS = [
    _act("bns-2023", "The Bharatiya Nyaya Sanhita, 2023", "BNS"),
    _act("ipc-1860", "The Indian Penal Code, 1860", "IPC", "Penal Code", repealed=True),
    _act("it-2000", "The Information Technology Act, 2000", "IT Act", "IT"),
    _act("iea-1872", "The Indian Evidence Act, 1872", "IEA", "Evidence Act", repealed=True),
    _act("constitution-1950", "The Constitution of India, 1950", "Constitution"),
    _act("cpc-1908", "The Code of Civil Procedure, 1908", "CPC", "Civil Procedure Code"),
    _act("companies-2013", "The Companies Act, 2013", "Companies Act"),
    _act("companies-1956", "The Companies Act, 1956", "Companies Act", repealed=True),
]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("s. 302 IPC", ["ipc-1860 302"]),
        ("ipc 302", ["ipc-1860 302"]),
        ("302 of the Indian Penal Code", ["ipc-1860 302"]),
        ("What is section 65-b of the Evidence Act 1872?", ["iea-1872 65B"]),
        ("Article 21", ["constitution-1950 21"]),
        ("Sections 103(1), 105 and 106 of BNS", ["bns-2023 103", "bns-2023 105", "bns-2023 106"]),
        ("IPC 420 or BNS 318(4)?", ["ipc-1860 420", "bns-2023 318"]),
        ("Companies Act section 5", ["companies-2013 5"]),
        ("Companies Act, 1956, section 5", ["companies-1956 5"]),
        ("BNS 2023 section 303", ["bns-2023 303"]),
        ("Order 39 rule 1 of the Civil Procedure Code", ["cpc-1908 1 XXXIX"]),
        ("rule 11 of Order VII CPC", ["cpc-1908 11 VII"]),
        ("CPC O. VII r. 11", ["cpc-1908 11 VII"]),
        ("Section 5", []),
        ("Under the BNS, is a theft of 5000 rupees minor?", []),
    ],
)
def test_sections_named_in_a_question(question: str, expected: list[str]) -> None:
    found = find_references(question, ACTS).units
    named = [f"{unit.act_id} {unit.number} {unit.order or ''}".strip() for unit in found]
    assert named == expected


def test_a_two_letter_act_name_must_be_in_capitals() -> None:
    assert find_references("Is it legal?", ACTS).acts == ()
    assert [act.id for act in find_references("Is the IT Act strict?", ACTS).acts] == ["it-2000"]


def test_passages_cover_every_word_and_stay_short(sample: MemoryStore) -> None:
    act = sample._acts[NEW]
    long_text = "A borrower shall return the book. " * 100
    section = act.provisions[0].children[0].model_copy(update={"text": long_text})
    long_act = act.model_copy(update={"provisions": (section, *act.provisions[1:])})
    cut = list(passages(long_act))
    assert all(len(passage.body) <= MAX_LENGTH for passage in cut)
    joined = " ".join(passage.body for passage in cut).split()
    assert joined == [w for p in long_act.walk() for w in p.text.split()]


def _ids(store: Store, query: str) -> list[str]:
    return [hit.found.passage.unit_id for hit in search(store, query, 10)]


@pytest.mark.parametrize(
    ("query", "first"),
    [
        ("What happens if I return a book late?", f"{NEW}/s5"),
        ("Can I appeal against a library's decision?", f"{NEW}/s7"),
        ("ink spilled on an atlas", f"{NEW}/s6"),
        ("section 3 of the Lending Libraries Act", f"{NEW}/s3"),
    ],
)
def test_the_right_section_comes_first(store: Store, query: str, first: str) -> None:
    assert _ids(store, query)[0] == first


def test_an_old_section_brings_its_new_counterpart(store: Store) -> None:
    assert _ids(store, "s. 9 Old Sample Libraries Act")[:2] == [f"{OLD}/s9", f"{NEW}/s5"]


def test_repealed_acts_are_searched_only_when_named(store: Store) -> None:
    assert all(id_.startswith(NEW) for id_ in _ids(store, "fine for a late book"))
    assert f"{OLD}/s9" in _ids(store, "fine in the Old Sample Libraries Act")


def test_an_omitted_section_can_be_looked_up(store: Store) -> None:
    assert _ids(store, "SLA 1951 s. 9A")[0] == f"{OLD}/s9a"


@pytest.mark.parametrize("query", ["the of and", "zzzz", "' | !& :*"])
def test_a_query_without_useful_words_finds_nothing(store: Store, query: str) -> None:
    assert _ids(store, query) == []


def test_search_endpoint(store: Store) -> None:
    with TestClient(create_app(store)) as client:
        body = client.get("/api/v1/search", params={"q": "damaged atlas", "limit": 1}).json()
        assert client.get("/api/v1/search", params={"q": ""}).status_code == 422
    assert body["query"] == "damaged atlas"
    assert body["hits"] == [
        {
            "provision": {
                "id": f"{NEW}/s6",
                "label": "SLLA s. 6",
                "heading": "Damage to a book",
            },
            "act_title": "The Sample Lending Libraries Act, 2024",
            "snippet": body["hits"][0]["snippet"],
        }
    ]
    assert "atlas" in body["hits"][0]["snippet"]
