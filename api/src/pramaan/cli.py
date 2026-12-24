"""Command line: check and load Acts, migrate the database, export the API contract."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from pramaan.app import create_app
from pramaan.checks import find_problems
from pramaan.law import Act, Mapping
from pramaan.ledger import forget_answers
from pramaan.migrate import migrate
from pramaan.question_checks import find_question_problems, read_questions
from pramaan.settings import Settings
from pramaan.store import MemoryStore, Pool, count_words, save_act, save_mappings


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
                for act in acts:
                    save_act(pool, act)
                count_words(pool)
                forget_answers(pool)
            print(f"Loaded {len(acts)} of {len(args.files)}.")
        case "load-mappings":
            rows = TypeAdapter(list[Mapping]).validate_json(args.file.read_text("utf-8"))
            with _open_pool() as pool:
                save_mappings(pool, rows)
            print(f"Loaded {len(rows)} mappings.")
        case "migrate":
            with _open_pool() as pool:
                print("\n".join(migrate(pool)) or "Already up to date.")
        case "export-contract":
            schema = create_app(MemoryStore([])).openapi()
            args.file.write_text(json.dumps(schema, indent=2) + "\n", "utf-8")
    if not all_passed:
        sys.exit(1)
