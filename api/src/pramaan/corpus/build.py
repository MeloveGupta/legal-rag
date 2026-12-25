"""Turns the PDFs in the catalog into Act files.

``uv run python -m pramaan.corpus.build ../acts --cache /tmp/pdfs bns-2023 ipc-1860``
builds those two. Without ids it builds every Act in the catalog. Only Acts that pass the checks
are written. The rest are listed with their problems.
"""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from pydantic import TypeAdapter

from pramaan.checks import find_problems
from pramaan.corpus.catalog import CatalogEntry, fetch, file_url, read_catalog
from pramaan.corpus.pages import Document, read_pdf
from pramaan.corpus.titled import read_titled_pdf
from pramaan.corpus.tree import ParseError, names_act, parse_act
from pramaan.law import Act, ContentsEntry, Model, Provision, Source

INDIA_CODE = "India Code, Legislative Department, Government of India"
INCOME_TAX_DEPARTMENT = "Income Tax Department, Government of India"
CORRECTIONS = Path(__file__).with_name("corrections.json")

# Later changes that the official PDFs lack, by provision, as a sentence for the reader.
MISSING_CHANGES: dict[str, str] = json.loads(
    Path(__file__).with_name("missing_changes.json").read_text("utf-8")
)


class Correction(Model):
    """A slip in an Act's printed contents list, checked by eye against the Act itself."""

    number: str
    heading: str
    after: str | None = None  # adds this entry after that number
    printed_as: str | None = None  # replaces the entry with this wrong number
    remove: bool = False  # listed twice, or not printed in the Act itself
    reason: str


Corrections = TypeAdapter(dict[str, tuple[Correction, ...]])


def correct(
    contents: tuple[ContentsEntry, ...], corrections: tuple[Correction, ...]
) -> tuple[ContentsEntry, ...]:
    entries = list(contents)
    for fix in corrections:
        entry = ContentsEntry(number=fix.number, heading=fix.heading)
        if fix.after:
            entries.insert([e.number for e in entries].index(fix.after) + 1, entry)
        elif fix.printed_as:
            entries[entries.index(entry.model_copy(update={"number": fix.printed_as}))] = entry
        elif fix.remove:
            entries.remove(entry)
    return tuple(entries)


def warn(provision: Provision, changes: dict[str, str]) -> Provision:
    """Marks the provisions whose official PDF is behind the law."""
    children = tuple(warn(child, changes) for child in provision.children)
    change = changes.get(provision.id)
    return provision.model_copy(update={"missing_change": change, "children": children})


def download(file: str, cache: Path, page: str | None = None) -> Path:
    path = cache / f"{file}.pdf"
    if not path.exists() and page:
        raise ValueError(f"Save {page} as {path}. The site refuses downloads by programs.")
    if not path.exists():
        part = path.with_suffix(".part")
        part.write_bytes(fetch(file_url(file)))
        part.rename(path)
    return path


def is_english(document: Document) -> bool:
    text = "".join(line.text for line in document.lines[:60])
    return sum("\u0900" <= c <= "\u097f" for c in text) < 0.2 * len(text)


def build(
    entry: CatalogEntry, cache: Path, corrections: tuple[Correction, ...]
) -> tuple[Act | None, list[str]]:
    problems = ["India Code has no English PDF."]
    for file in entry.files:
        try:
            path = download(file, cache, entry.url)
            document = read_titled_pdf(path) if entry.url else read_pdf(path)
            if not is_english(document):
                continue
            if not names_act(document, entry.title):
                problems = ["The PDF is of another Act."]
                continue
            contents, provisions = parse_act(document, entry.id)
            contents = correct(contents, corrections)
        except (ParseError, ValueError) as error:
            problems = [str(error)]
            continue
        retrieved = datetime.fromtimestamp(path.stat().st_mtime, UTC).date()
        act = Act(
            **entry.model_dump(exclude={"item", "files", "url"}),
            source=Source.model_validate(
                {
                    "url": entry.url or file_url(file),
                    "publisher": INCOME_TAX_DEPARTMENT if entry.url else INDIA_CODE,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "retrieved_on": retrieved,
                }
            ),
            printed_contents=contents,
            provisions=tuple(warn(p, MISSING_CHANGES) for p in provisions),
        )
        problems = find_problems(act)
        if not problems:
            return act, []
    return None, problems


def _build_to_file(
    entry: CatalogEntry, out: Path, cache: Path, corrections: tuple[Correction, ...]
) -> tuple[str, list[str]]:
    act, problems = build(entry, cache, corrections)
    path = out / f"{entry.id}.json"
    if act:
        row = act.model_dump(mode="json", exclude_defaults=True)
        path.write_text(json.dumps(row, indent=1, ensure_ascii=False) + "\n", "utf-8")
    else:
        path.unlink(missing_ok=True)
    return entry.id, problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--cache", type=Path, required=True, help="folder for downloaded PDFs")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    args.cache.mkdir(parents=True, exist_ok=True)

    entries = [e for e in read_catalog() if not args.ids or e.id in args.ids]
    if unknown := set(args.ids) - {e.id for e in entries}:
        sys.exit(f"Not in the catalog: {sorted(unknown)}")
    corrections = Corrections.validate_json(CORRECTIONS.read_text("utf-8"))
    built = 0
    with ProcessPoolExecutor() as pool:
        jobs = [
            pool.submit(_build_to_file, e, args.out, args.cache, corrections.get(e.id, ()))
            for e in entries
        ]
        for job in jobs:
            act_id, problems = job.result()
            built += not problems
            if problems:
                print(f"SKIP {act_id}: {problems[0]} ({len(problems)} in all)")
    print(f"Built {built} of {len(entries)}.")


if __name__ == "__main__":
    main()
