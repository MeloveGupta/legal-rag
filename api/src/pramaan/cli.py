"""Command line: check and load Acts, migrate the database, export the API contract."""

import argparse
import json
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from pramaan.app import cloudflare_chat, create_app, groq_chat
from pramaan.checks import find_problems
from pramaan.embeddings import Cloudflare
from pramaan.law import Act, Mapping
from pramaan.ledger import forget_answers
from pramaan.meaning import SearchByMeaning, make_vectors
from pramaan.migrate import migrate
from pramaan.model_comparison import collect_answers, pick_questions, report
from pramaan.models import ChatModel
from pramaan.question_checks import find_question_problems, read_questions
from pramaan.settings import Settings
from pramaan.store import (
    MemoryStore,
    Pool,
    PostgresStore,
    count_words,
    database_bytes,
    save_act,
    save_changed,
    save_mappings,
)


def _open_pool() -> Pool:
    url = Settings().database_url
    if url is None:
        sys.exit("Set DATABASE_URL first.")
    return Pool(url.get_secret_value(), min_size=1, kwargs={"prepare_threshold": None})


def _read_checked(files: list[Path]) -> tuple[list[Act], bool]:
    """Returns the Acts that pass, and whether every file passed."""
    passed = []
    for file in files:
        try:
            act = Act.model_validate_json(file.read_text("utf-8"))
            problems = find_problems(act)
        except ValidationError as error:
            problems = [f"{e['loc']}: {e['msg']}" for e in error.errors()]
        if problems:
            print(f"FAIL {file}")
            for problem in problems:
                print(f"     {problem}")
        else:
            print(f"ok   {file}")
            passed.append(act)
    return passed, len(passed) == len(files)


def _cloudflare() -> Cloudflare:
    settings = Settings()
    if settings.cloudflare_account_id is None or settings.cloudflare_api_token is None:
        sys.exit("Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN first.")
    return Cloudflare(
        settings.cloudflare_account_id, settings.cloudflare_api_token.get_secret_value()
    )


def _compare_search(args: argparse.Namespace) -> None:
    # Only the tests need numpy, so the deployed API does without it.
    from pramaan.comparison import check_models, compare, compare_sizes, pick_acts

    cloudflare = _cloudflare()
    print("\n".join(check_models(cloudflare)), flush=True)
    if args.passages == 0:
        return
    questions = read_questions(args.questions)
    acts = pick_acts(_read_acts(args.acts), questions, args.passages)
    with _open_pool() as pool:
        _fill_empty(pool, acts, args.mappings)
        run = compare_sizes if args.sizes else compare
        report = run(PostgresStore(pool), acts, questions, cloudflare, args.saved)
    print(report)
    args.report.write_text(report, "utf-8")


def _compare_models(args: argparse.Namespace) -> None:
    settings = Settings()
    providers: dict[str, Callable[[Settings, str], ChatModel | None]] = {
        "cloudflare": cloudflare_chat,
        "cloudflare-no-thinking": partial(cloudflare_chat, thinks=False),
        "groq": groq_chat,
    }
    models = {}
    for name in args.models:
        provider, _, model_id = name.partition(":")
        model = providers[provider](settings, model_id) if provider in providers else None
        if model is None:
            sys.exit(f"{name}: write provider:model, and set the keys of that provider.")
        models[name] = model
    questions = pick_questions(read_questions(args.questions), args.size)
    with _open_pool() as pool:
        store = PostgresStore(pool)
        if not store.meaning_is_ready():
            sys.exit("Finish making vectors first, or the models would be judged on worse search.")
        by_meaning = SearchByMeaning(store, _cloudflare())
        answers = collect_answers(store, models, questions, args.saved, by_meaning)
    text = report(questions, answers)
    print(text)
    args.report.write_text(text, "utf-8")


def _read_acts(files: list[Path]) -> list[Act]:
    return [Act.model_validate_json(file.read_text("utf-8")) for file in files]


def _fill_empty(pool: Pool, acts: list[Act], mappings: Path) -> None:
    """Loads the Acts for a comparison. Refuses a database that is in use, such as the live one."""
    if not migrate(pool):
        sys.exit("This database is already in use. Use an empty one.")
    for act in acts:
        save_act(pool, act)
    count_words(pool)
    save_mappings(pool, _read_mappings(mappings))


def _read_mappings(file: Path) -> list[Mapping]:
    return TypeAdapter(list[Mapping]).validate_json(file.read_text("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(prog="pramaan", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check parsed Act files")
    check.add_argument("files", nargs="+", type=Path)
    questions = commands.add_parser("check-questions", help="check the evaluation questions")
    questions.add_argument("questions", type=Path)
    questions.add_argument("acts", nargs="+", type=Path, help="the Act files they cite")
    load = commands.add_parser("load", help="check Act files and load those that pass")
    load.add_argument("files", nargs="+", type=Path)
    mappings = commands.add_parser("load-mappings", help="replace the old-to-new mappings")
    mappings.add_argument("file", type=Path)
    comparison = commands.add_parser(
        "compare-search",
        help="compare ways of searching, in an empty database that is only for this",
    )
    comparison.add_argument("questions", type=Path)
    comparison.add_argument("acts", nargs="+", type=Path)
    comparison.add_argument("--mappings", type=Path, required=True)
    comparison.add_argument("--passages", type=int, default=15_000, help="0 checks the models only")
    comparison.add_argument(
        "--sizes", action="store_true", help="compare vector lengths for the chosen model instead"
    )
    comparison.add_argument("--saved", type=Path, default=Path(".vectors"))
    comparison.add_argument("--report", type=Path, required=True)
    models = commands.add_parser(
        "compare-models",
        help="compare models on their answers, from the Acts already in the database",
    )
    models.add_argument("questions", type=Path)
    models.add_argument("--models", nargs="+", required=True, help="such as groq:llama-3")
    models.add_argument("--size", type=int, default=42, help="how many questions to ask")
    models.add_argument("--saved", type=Path, default=Path(".answers/answers.jsonl"))
    models.add_argument("--report", type=Path, required=True)
    vectors = commands.add_parser("make-vectors", help="prepare loaded Acts for meaning search")
    vectors.add_argument("--most", type=int, default=35_000, help="leaves allowance for visitors")
    commands.add_parser("migrate", help="bring the database schema up to date")
    contract = commands.add_parser("export-contract", help="write the OpenAPI file")
    contract.add_argument("file", type=Path)
    args = parser.parse_args()

    all_passed = True
    match args.command:
        case "check":
            _, all_passed = _read_checked(args.files)
        case "check-questions":
            acts, all_passed = _read_checked(args.acts)
            found = find_question_problems(read_questions(args.questions), acts)
            print("\n".join(found) or "The questions are fine.")
            all_passed = all_passed and not found
        case "load":
            acts, all_passed = _read_checked(args.files)
            with _open_pool() as pool:
                changed = save_changed(pool, acts)
                count_words(pool)
                forget_answers(pool)
                size = database_bytes(pool)
            print(f"Loaded {changed}. The other {len(acts) - changed} had not changed.")
            print(f"The database is {size / 1e6:.0f} MB.")
        case "make-vectors":
            with _open_pool() as pool:
                made, missing = make_vectors(pool, _cloudflare(), args.most)
                if made:
                    # Better search can change any answer.
                    forget_answers(pool)
                size = database_bytes(pool)
            print(f"The database is {size / 1e6:.0f} MB.")
            print(f"Made {made} vectors. {missing} passages still need one.")
            if missing:
                print(f"::warning::Run this again after 00:00 UTC. {missing} passages are left.")
        case "load-mappings":
            rows = _read_mappings(args.file)
            with _open_pool() as pool:
                save_mappings(pool, rows)
            print(f"Loaded {len(rows)} mappings.")
        case "compare-search":
            _compare_search(args)
        case "compare-models":
            _compare_models(args)
        case "migrate":
            with _open_pool() as pool:
                print("\n".join(migrate(pool)) or "Already up to date.")
        case "export-contract":
            schema = create_app(MemoryStore([])).openapi()
            args.file.write_text(json.dumps(schema, indent=2) + "\n", "utf-8")
    if not all_passed:
        sys.exit(1)
