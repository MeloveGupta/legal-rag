"""Links the three repealed criminal Acts to the ones that replaced them, section by section.

``uv run python -m pramaan.corpus.mappings ../acts ../mappings/old-to-new.json --cache /tmp/pdfs``

The section numbers come from three comparison tables by the Central Academy for Police Training,
Bhopal. Only the numbers and "No change" are taken. The notes are written here, and each link is
checked against the text of both Acts.
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from pramaan.corpus.catalog import fetch
from pramaan.corpus.pages import table_cells
from pramaan.law import Act, Mapping, MappingRelation, Provision, ProvisionKind, ProvisionStatus

BASE = "https://www.keralaprisons.gov.in/userfiles/act-and-rules"


@dataclass(frozen=True)
class Table:
    file: str
    new_act: str
    old_act: str
    old_column: int

    @property
    def url(self) -> str:
        return f"{BASE}/{self.file}.pdf"


TABLES = (
    Table("comparison_summary_BNS_to_IPC", "bns-2023", "ipc-1860", 2),
    Table("comparison_summary_BNSS_to_CrPC", "bnss-2023", "crpc-1973", 2),
    Table("comparison_summary_BSA_to_IEA", "bsa-2023", "evidence-1872", 1),
)

# Sections that people still ask about, although nothing took their exact place.
NOTES = {
    "ipc-1860/s124a": "Sedition was left out. BNS section 152 punishes acts that endanger the "
    "sovereignty, unity and integrity of India, in different words.",
    "ipc-1860/s377": "Left out. No section of the BNS replaces it.",
    "ipc-1860/s497": "Adultery was left out. The Supreme Court had struck it down in 2018.",
    "ipc-1860/s309": "Attempt to die by suicide was left out as a general offence. BNS section 226 "
    "covers only an attempt made to compel or restrain a public servant.",
}

# Links that the tables leave out: gang rape of a girl under sixteen, and membership of an unlawful
# assembly. Checked by reading both sections.
EXTRA = {"ipc-1860": (("ipc-1860/s376da", "bns-2023/s70/2"), ("ipc-1860/s143", "bns-2023/s189/2"))}

_ACT_NAMES = re.compile(
    r"indian penal code|bharatiya nyaya sanhita|bharatiya nagarik suraksha sanhita|sanhita"
    r"|code of criminal procedure|indian evidence act|bharatiya sakshya adhiniyam|adhiniyam|code"
)
_NUMBERS = frozenset(
    [
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
        "twelve",
        "fourteen",
        "fifteen",
        "twenty",
        "thirty",
        "sixty",
        "ninety",
        "hundred",
        "thousand",
        "lakh",
        "lakhs",
        "crore",
        "half",
        "fourth",
        "third",
        "second",
    ]
)
_SECTION = re.compile(r"(\d+)-?([A-Z]*)((?:\([0-9a-z]+\))*)([a-z]?)(?![a-z])")
_RANGE = re.compile(r"(\d+)\s*to\s*(\d+)")
_EXTRA_PARTS = re.compile(r"(?<=\))(?:/|&|,)((?:\([0-9a-z]+\))+)")


@dataclass(frozen=True)
class Sections:
    """The provisions of one Act by id, to turn printed numbers into ids that exist."""

    act_id: str
    provisions: dict[str, Provision]

    @classmethod
    def read(cls, path: Path) -> "Sections":
        act = Act.model_validate_json(path.read_text("utf-8"))
        return cls(act.id, {p.id: p for top in act.provisions for p in top.walk()})

    def find(self, cell: str) -> list[str]:
        """The ids named in a cell such as "376(1) & 376(2)", "230 to 232, 255" or "3, para 1"."""
        cell = re.sub(r"(?i)\bpara\s*\d+|clause-?\s*\d+", "", cell)
        if match := re.search(r"(?i)(first|second)?\s*proviso to section\s*(\d+)", cell):
            number = 2 if (match[1] or "").lower() == "second" else 1
            return [self._part(match[2], f"proviso-{number}")]
        if match := re.search(r"(?i)expla.*to section\s*(\d+)|(\d+[A-Z]*)\s*expla", cell):
            return [self._part(match[1] or match[2], "explanation-1")]
        cell = _RANGE.sub(lambda m: ",".join(str(n) for n in range(int(m[1]), int(m[2]) + 1)), cell)
        tight = re.sub(r"[\s\]]", "", cell.replace("and", "&"))
        found: list[str] = []
        previous = ""
        for piece in re.split(r"[,&/]", _EXTRA_PARTS.sub(lambda m: "," + m[1], tight)):
            if piece.startswith("("):  # "(2)" in "309(1), (2)"
                parts = re.findall(r"\((\w+)\)", piece)
            elif match := _SECTION.search(piece):
                previous = f"s{match[1]}{match[2].lower()}"
                parts = re.findall(r"\((\w+)\)", match[3]) + ([match[4]] if match[4] else [])
            else:
                continue
            found.append(self._nearest("/".join([previous, *parts])))
        return list(dict.fromkeys(found))

    def _nearest(self, path: str) -> str:
        while f"{self.act_id}/{path}" not in self.provisions:
            if "/" not in path:
                raise ValueError(f"{self.act_id} has no {path}")
            path = path.rpartition("/")[0]
        return f"{self.act_id}/{path}"

    def _part(self, number: str, slug: str) -> str:
        section = self.provisions[f"{self.act_id}/s{number.lower()}"]
        return next((p.id for p in section.walk() if p.id.endswith(slug)), section.id)

    def text(self, identity: str) -> str:
        return " ".join(p.text for p in self.provisions[identity].walk())

    def section_of(self, identity: str) -> str:
        return "/".join(identity.split("/")[:2])


def read_table(path: Path) -> list[list[str]]:
    """The rows of a table ruled with lines. A row that runs over a page is joined up again."""
    rows: list[list[str]] = []
    for page in pdfium.PdfDocument(path):
        lines = []
        for item in page.get_objects():
            if item.type == raw.FPDF_PAGEOBJ_PATH:
                left, bottom, right, top = item.get_bounds()
                if right - left < 2 and top - bottom > 5:
                    lines.append((round(left), round(top), round(bottom)))
        columns = sorted({x for x, _, _ in lines})
        spans = sorted({(top, bottom) for x, top, bottom in lines if x == columns[0]}, reverse=True)
        for cells in table_cells(page, columns, spans):
            if rows and not any(cells[:3]):
                rows[-1][3] += f" {cells[3]}"
            else:
                rows.append(cells)
    return rows


def _is_new(cell: str) -> bool:
    return bool(re.match(r"(?i)^(-|new\b)", cell.strip()))


def link(table: Table, rows: list[list[str]], old: Sections, new: Sections) -> Iterator[Mapping]:
    pairs: list[tuple[str, str, bool]] = []
    for row in rows[1:]:
        old_cell, summary = row[table.old_column], row[3]
        new_ids = new.find(row[0])
        if _is_new(old_cell):
            for new_id in new_ids:
                yield _mapping(table, None, new_id, MappingRelation.NEW, "")
            continue
        unchanged = bool(re.match(r"(?i)no change\b(?!\s+(?:except|in|but))", summary))
        pairs += [(o, n, unchanged) for n in new_ids for o in old.find(old_cell)]

    pairs += [(o, n, False) for o, n in EXTRA.get(old.act_id, ())]
    pairs = _without_wholes(pairs)
    sources, targets = defaultdict(set), defaultdict(set)
    for old_id, new_id, _ in pairs:
        sources[new_id].add(old_id)
        targets[old_id].add(new_id)
    for old_id, new_id, unchanged in dict.fromkeys(pairs):
        same = unchanged and len(sources[new_id]) == 1 and len(targets[old_id]) == 1
        before, after = old.text(old_id), new.text(new_id)
        same = same and says_the_same(before, after)
        notes = []
        if len(sources[new_id]) > 1:
            notes.append(f"Merges {len(sources[new_id])} older provisions.")
        if len(targets[old_id]) > 1:
            notes.append(f"Split into {len(targets[old_id])} provisions.")
        if new_id.count("/") > 1 and old_id.count("/") == 1:
            section = new_id.split("/")[1].removeprefix("s").upper()
            notes.append(f"Now part of section {section}.")
        relation = MappingRelation.SAME if same else MappingRelation.CHANGED
        yield _mapping(table, old_id, new_id, relation, " ".join(notes))

    kept = {old.section_of(old_id) for old_id, _, _ in pairs}
    for identity, provision in old.provisions.items():
        in_force = provision.status is ProvisionStatus.IN_FORCE
        if provision.kind is ProvisionKind.SECTION and in_force and identity not in kept:
            note = NOTES.get(identity, "")
            yield _mapping(table, identity, None, MappingRelation.DROPPED, note)


def _without_wholes(pairs: list[tuple[str, str, bool]]) -> list[tuple[str, str, bool]]:
    """Leaves out "2 replaces 2" where the table goes on to match the parts of both sections."""
    return [
        (o, n, same)
        for o, n, same in pairs
        if not any(b.startswith(f"{n}/") and (a == o or a.startswith(f"{o}/")) for a, b, _ in pairs)
    ]


def says_the_same(before: str, after: str) -> bool:
    """Whether only names, cross-references and a few words differ. "Three" to "five" is a change.

    The tables say "No change" of some sections that did change, so this has the last word.
    """
    old, new = _words(before), _words(after)
    matcher = SequenceMatcher(None, old, new, autojunk=False)
    edits = [(old[a:b], new[c:d]) for tag, a, b, c, d in matcher.get_opcodes() if tag != "equal"]
    longest = max((len(words) for edit in edits for words in edit), default=0)
    numbers = any(_NUMBERS & (set(was) ^ set(now)) for was, now in edits)
    return matcher.ratio() > 0.9 and longest <= 4 and not numbers


def _words(text: str) -> list[str]:
    """The words, without section numbers and with the names of the Acts made alike."""
    text = _ACT_NAMES.sub("act", text.lower())
    return [word for word in re.findall(r"\w+", text) if not re.search(r"\d", word)]


def _mapping(
    table: Table, old_id: str | None, new_id: str | None, relation: MappingRelation, note: str
) -> Mapping:
    return Mapping.model_validate(
        {
            "old_id": old_id,
            "new_id": new_id,
            "relation": relation,
            "note": note,
            "source_url": table.url,
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acts", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--cache", type=Path, required=True, help="folder for downloaded PDFs")
    args = parser.parse_args()
    found: list[Mapping] = []
    for table in TABLES:
        path = args.cache / f"{table.file}.pdf"
        if not path.exists():
            path.write_bytes(fetch(table.url))
        old, new = (Sections.read(args.acts / f"{i}.json") for i in (table.old_act, table.new_act))
        found += link(table, read_table(path), old, new)
    rows = [m.model_dump(mode="json", exclude_defaults=True) for m in found]
    args.out.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(Counter(m.relation.value for m in found))


if __name__ == "__main__":
    main()
