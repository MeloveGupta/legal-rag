from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from pramaan.app import create_app
from pramaan.contract import Answer, AnswerStatus
from pramaan.migrate import migrate
from pramaan.sample_answers import sample_answers
from pramaan.store import MemoryStore, Pool, PostgresStore, Store, save_act

ACT = "sample-libraries-2024"


@pytest.fixture
def client(store: Store) -> Iterator[TestClient]:
    with TestClient(create_app(store)) as client:
        yield client


def test_health_says_where_the_data_comes_from(client: TestClient, store: Store) -> None:
    assert client.get("/api/health").json() == {"status": "ok", "data": store.data_source}


def test_stats_count_acts_and_units(client: TestClient) -> None:
    stats = client.get("/api/v1/stats").json()
    assert (stats["acts"], stats["units"]) == (2, 13)


def test_acts_are_listed_by_title(client: TestClient) -> None:
    titles = [act["title"] for act in client.get("/api/v1/acts").json()]
    assert titles == ["The Sample Lending Libraries Act, 2024", "The Sample Libraries Act, 1951"]


def test_an_outline_stops_at_sections(client: TestClient) -> None:
    contents = client.get(f"/api/v1/acts/{ACT}").json()["contents"]
    assert [item["number"] for item in contents] == ["I", "II", "III", None]
    sections = contents[2]["children"]
    assert [item["number"] for item in sections] == ["5", "6", "7"]
    assert all(item["children"] == [] for item in sections)


def test_a_section_comes_with_its_clauses_and_neighbours(client: TestClient) -> None:
    page = client.get(f"/api/v1/provisions/{ACT}/s5").json()
    assert page["provision"]["label"] == "SLLA s. 5"
    assert [child["label"] for child in page["provision"]["children"]] == [
        "SLLA s. 5(1)",
        "SLLA s. 5(2)",
        "SLLA s. 5(3)",
        "SLLA s. 5, explanation",
    ]
    assert page["provision"]["children"][2]["children"][1]["label"] == "SLLA s. 5(3)(b)"
    assert [crumb["label"] for crumb in page["breadcrumbs"]] == ["SLLA Chapter III"]
    assert page["previous"]["label"] == "SLLA s. 4"
    assert page["next"]["label"] == "SLLA s. 6"


def test_a_clause_opens_its_whole_section(client: TestClient) -> None:
    page = client.get(f"/api/v1/provisions/{ACT}/s5/3/b").json()
    assert page["provision"]["id"] == f"{ACT}/s5"


def test_the_first_section_has_nothing_before_it(client: TestClient) -> None:
    page = client.get(f"/api/v1/provisions/{ACT}/s1").json()
    assert page["previous"] is None
    assert page["next"]["id"] == f"{ACT}/s2"


@pytest.mark.parametrize(
    "path",
    [
        "acts/none-1900",
        f"provisions/{ACT}/s99",
        f"provisions/{ACT}/s5/9",
        "provisions/none-1900/s1",
    ],
)
def test_unknown_ids_are_not_found(client: TestClient, path: str) -> None:
    assert client.get(f"/api/v1/{path}").status_code == 404


def test_a_mapping_is_found_from_either_side(client: TestClient) -> None:
    for provision_id in ("sample-libraries-1951/s8", f"{ACT}/s4/1", f"{ACT}/s4"):
        found = client.get("/api/v1/mappings", params={"provision_id": provision_id}).json()
        assert [(m["old"]["label"], m["new"]["label"]) for m in found] == [
            ("SLA 1951 s. 8", "SLLA s. 4(1)")
        ]


def test_a_mapping_is_not_found_from_a_similar_number(client: TestClient) -> None:
    params = {"provision_id": "sample-libraries-1951/s"}
    assert client.get("/api/v1/mappings", params=params).json() == []


def test_acts_list_their_other_names(client: TestClient) -> None:
    assert "Sample Libraries Act" in client.get("/api/v1/acts").json()[0]["aliases"]


def test_units_without_a_heading_show_their_first_words(client: TestClient) -> None:
    contents = client.get(f"/api/v1/acts/{ACT}").json()["contents"]
    assert [e["opening"] for e in contents[3]["children"]] == [
        "The Central Lending Library.",
        "Every district library.",
    ]
    assert contents[2]["children"][0]["opening"] is None


def test_sample_questions_get_their_prepared_answers(sample: MemoryStore) -> None:
    with TestClient(create_app(sample)) as client:
        for answer in sample_answers():
            body = client.post("/api/v1/ask", json={"question": answer.question.upper()}).json()
            assert Answer.model_validate(body) == answer
        unknown = client.post("/api/v1/ask", json={"question": "Who may vote?"}).json()
        assert (unknown["question"], unknown["status"]) == ("Who may vote?", "not_covered")


def test_real_data_never_gets_a_sample_answer(database: PostgresStore) -> None:
    with TestClient(create_app(database)) as client:
        assert client.post("/api/v1/ask", json={"question": "Who may vote?"}).status_code == 503


def test_sample_answers_quote_the_sample_act_exactly(sample: MemoryStore) -> None:
    assert {answer.status for answer in sample_answers()} == set(AnswerStatus)
    for answer in sample_answers():
        for citation in (c for claim in answer.claims for c in claim.citations):
            provision = sample.provision(citation.provision.id)
            assert provision is not None
            assert provision.text[citation.start : citation.end] == citation.quote
            assert provision.pdf_page == citation.pdf_page


def test_both_stores_return_the_same_law(sample: MemoryStore, database: PostgresStore) -> None:
    assert database.acts() == sample.acts()
    for act_id, act in sample._acts.items():
        skeleton, expected = database.skeleton(act_id), sample.skeleton(act_id)
        assert skeleton is not None and expected is not None
        # The printed contents only serve the checks, so they are not stored.
        assert skeleton == expected.model_copy(update={"printed_contents": ()})
        for provision in act.walk():
            assert database.provision(provision.id) == provision


def test_loading_an_act_again_replaces_it(pool: Pool, database: PostgresStore) -> None:
    before = database.skeleton(ACT)
    source = MemoryStore.sample()._acts[ACT]
    save_act(pool, source)
    assert database.skeleton(ACT) == before


def test_migrations_run_once(pool: Pool) -> None:
    assert migrate(pool) == []
