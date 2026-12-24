"""Lists the central Acts on India Code and picks the official English PDF of each.

Run it to refresh ``catalog.json``: ``uv run python -m pramaan.corpus.catalog``.
"""

import json
import re
import time
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pydantic import Field, TypeAdapter

from pramaan.law import ActId, ActStatus, Model

API = "https://indiacode.gov.in/server/api"
CATALOG = Path(__file__).with_name("catalog.json")

ACTS = "69a0c1fb-7b22-4481-b16a-1dc59b5d02e6"
NOT_ENFORCED = "0cd83ff0-bdab-463b-b322-d01f147ad474"

# Well-known Acts get the short name that lawyers use, both to cite and in the id.
KNOWN: dict[str, tuple[str, str, tuple[str, ...]]] = {
    # title: (id, cited as, other names)
    "The Bharatiya Nyaya Sanhita, 2023": ("bns-2023", "BNS", ("Nyaya Sanhita",)),
    "The Bharatiya Nagarik Suraksha Sanhita, 2023": (
        "bnss-2023",
        "BNSS",
        ("Nagarik Suraksha Sanhita",),
    ),
    "The Bharatiya Sakshya Adhiniyam, 2023": ("bsa-2023", "BSA", ("Sakshya Adhiniyam",)),
    "The Code of Civil Procedure, 1908": ("cpc-1908", "CPC", ("Civil Procedure Code",)),
    "The Protection of Children from Sexual Offences Act, 2012": (
        "pocso-2012",
        "POCSO Act",
        ("POCSO",),
    ),
    "The Protection of Women from Domestic Violence Act, 2005": (
        "domestic-violence-2005",
        "Domestic Violence Act",
        ("DV Act", "PWDVA"),
    ),
    "The Narcotic Drugs and Psychotropic Substances Act, 1985": (
        "ndps-1985",
        "NDPS Act",
        ("NDPS",),
    ),
    "The Right to Information Act, 2005": ("rti-2005", "RTI Act", ("RTI",)),
    "The Information Technology Act, 2000": ("it-2000", "IT Act", ()),
    "The Negotiable Instruments Act, 1881": ("ni-1881", "NI Act", ("NIA",)),
    "The Motor Vehicles Act, 1988": ("mv-1988", "Motor Vehicles Act", ("MV Act", "MVA")),
    "The Insolvency and Bankruptcy Code, 2016": ("ibc-2016", "IBC", ()),
    "The Digital Personal Data Protection Act, 2023": ("dpdp-2023", "DPDP Act", ()),
    "The Central Goods and Services Tax Act, 2017": ("cgst-2017", "CGST Act", ("GST Act",)),
    "The Integrated Goods and Services Tax Act, 2017": ("igst-2017", "IGST Act", ()),
    "The Prevention of Money-Laundering Act, 2002": ("pmla-2002", "PMLA", ()),
    "The Unlawful Activities (Prevention) Act, 1967": ("uapa-1967", "UAPA", ()),
    "The Foreign Exchange Management Act, 1999": ("fema-1999", "FEMA", ("Foreign Exchange Act",)),
    "The Juvenile Justice (Care and Protection of Children) Act, 2015": (
        "juvenile-justice-2015",
        "JJ Act",
        ("Juvenile Justice Act",),
    ),
    "The Transfer of Property Act, 1882": (
        "tpa-1882",
        "Transfer of Property Act",
        ("TPA", "TP Act"),
    ),
    "The Medical Termination of Pregnancy Act, 1971": ("mtp-1971", "MTP Act", ()),
    "The Right of Children to Free and Compulsory Education Act, 2009": (
        "rte-2009",
        "RTE Act",
        ("Right to Education Act",),
    ),
    "The Real Estate (Regulation and Development) Act, 2016": ("rera-2016", "RERA", ()),
    "The Securities and Exchange Board of India Act, 1992": ("sebi-1992", "SEBI Act", ()),
    "The Limited Liability Partnership Act, 2008": ("llp-2008", "LLP Act", ()),
    "The Arbitration and Conciliation Act, 1996": ("arbitration-1996", "Arbitration Act", ()),
    "The Indian Contract Act, 1872": ("contract-1872", "Contract Act", ()),
    "The Companies Act, 2013": ("companies-2013", "Companies Act", ()),
    "The Consumer Protection Act, 2019": (
        "consumer-protection-2019",
        "Consumer Protection Act",
        ("CPA", "Consumer Act"),
    ),
    "The Hindu Marriage Act, 1955": ("hindu-marriage-1955", "Hindu Marriage Act", ("HMA",)),
    "The Hindu Succession Act, 1956": (
        "hindu-succession-1956",
        "Hindu Succession Act",
        ("HSA",),
    ),
}

# On India Code's list of Acts in force, but another Act on that list repealed it.
REPEALED = {
    # Repealing and Amending Act, 2016 (23 of 2016), First Schedule.
    "state-associated-banks-miscellaneous-provisions-1962": date(2016, 5, 6),
}

# Not in the central "Acts" collection. The CrPC there is a scan of the 1974 original, so this
# is India Code's amended copy, which it files under a State.
EXTRA = (
    {
        "id": "ipc-1860",
        "title": "The Indian Penal Code, 1860",
        "cite_as": "IPC",
        "act_number": "45 of 1860",
        "year": 1860,
        "status": "repealed",
        "aliases": ["Penal Code"],
        "in_force_from": "1862-01-01",
        "repealed_on": "2024-07-01",
        "item": "972afbe0-a2de-415d-9df5-8d70038056ad",
        "file": "337c7a03",
    },
    {
        "id": "crpc-1973",
        "title": "The Code of Criminal Procedure, 1973",
        "cite_as": "CrPC",
        "aliases": ["Criminal Procedure Code"],
        "act_number": "2 of 1974",
        "year": 1973,
        "status": "repealed",
        "in_force_from": "1974-04-01",
        "repealed_on": "2024-07-01",
        "item": "02baf368-ffdf-459c-a189-e4819e0b833c",
        "file": "dad067ad",
    },
    {
        "id": "evidence-1872",
        "title": "The Indian Evidence Act, 1872",
        "cite_as": "Evidence Act",
        "aliases": ["IEA"],
        "act_number": "1 of 1872",
        "year": 1872,
        "status": "repealed",
        "in_force_from": "1872-09-01",
        "repealed_on": "2024-07-01",
        "item": "b62073e0-4d33-4348-8eda-d92af40af24b",
        "file": "4a3677bf",
    },
    {
        "id": "constitution-1950",
        "title": "The Constitution of India",
        "cite_as": "Constitution",
        "aliases": ["Indian Constitution", "COI"],
        "year": 1950,
        "status": "in_force",
        "in_force_from": "1950-01-26",
        "item": "544213ec-4072-44b2-a6fc-69fb84df2001",
        "file": "2bd776ff",
    },
)

_SMALL_WORDS = {"the", "act", "and", "of", "for", "in", "to", "on", "a", "by", "etc"}


class CatalogEntry(Model):
    id: ActId
    title: str
    cite_as: str
    aliases: tuple[str, ...] = ()
    act_number: str | None = None
    year: int
    status: ActStatus
    in_force_from: date | None = None
    repealed_on: date | None = None
    item: str = ""
    files: tuple[str, ...]
    url: str | None = Field(None, description="Set when the PDF is not from India Code.")

    @property
    def page_url(self) -> str:
        return f"https://indiacode.gov.in/items/{self.item}"


# Only on the Income Tax Department's site, which has to be opened in a browser.
INCOME_TAX = CatalogEntry(
    id="income-tax-2025",
    title="The Income-tax Act, 2025",
    cite_as="Income-tax Act",
    aliases=("Income Tax Act", "ITA"),
    act_number="30 of 2025",
    year=2025,
    status=ActStatus.IN_FORCE,
    in_force_from=date(2026, 4, 1),
    files=("income-tax-2025",),
    url="https://www.incometaxindia.gov.in/documents/d/guest/income_tax_act_2025_as_amended_by_fa_act_2026-pdf",
)

Catalog = TypeAdapter(tuple[CatalogEntry, ...])


def file_url(file: str) -> str:
    return f"{API}/core/bitstreams/{file}/content"


def read_catalog() -> tuple[CatalogEntry, ...]:
    return Catalog.validate_json(CATALOG.read_text("utf-8"))


def fetch(url: str) -> bytes:
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                return bytes(response.read())
        except OSError:
            if attempt == 4:
                raise
            time.sleep(2**attempt)
    raise AssertionError


def _get(path: str, **query: object) -> Any:
    return json.loads(fetch(f"{API}{path}?{urllib.parse.urlencode(query)}"))


def _items(collection: str) -> Iterator[dict[str, Any]]:
    page, pages = 0, 1
    while page < pages:
        found = _get(
            "/discover/search/objects",
            scope=collection,
            dsoType="item",
            size=100,
            page=page,
            sort="dc.title,ASC",
        )["_embedded"]["searchResult"]
        pages = found["page"]["totalPages"]
        for result in found["_embedded"]["objects"]:
            yield result["_embedded"]["indexableObject"]
        page += 1


def _english_files(item: str) -> tuple[str, ...]:
    """The PDFs that are not marked as Hindi. The builder uses the first that parses."""
    bundles = _get(f"/core/items/{item}/bundles", embed="bitstreams")["_embedded"]["bundles"]
    return tuple(
        file["uuid"]
        for bundle in bundles
        if bundle["name"] == "ORIGINAL"
        for file in bundle["_embedded"]["bitstreams"]["_embedded"]["bitstreams"]
        if file["name"].lower().endswith(".pdf")
        and not re.match(r"h+[\W_]*\d|.*hindi|.*hi\.pdf", file["name"].lower())
    )


def _date(text: str | None) -> date | None:
    for pattern in ("%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text or "", pattern).date()
        except ValueError:
            continue
    return None


def _title(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip(" .").replace(" )", ")")
    return re.sub(r",?\s*(\d{4})$", r", \1", name)


def _slug(title: str, year: int) -> str:
    words = re.sub(r"['\u2019]", "", title.lower())
    kept = [w for w in re.findall(r"[a-z0-9]+", words) if w not in _SMALL_WORDS and w != str(year)]
    return "-".join([*kept, str(year)])


def _entry(item: dict[str, Any], status: ActStatus) -> CatalogEntry:
    def value(key: str) -> str | None:
        values = item["metadata"].get(key)
        return values[0]["value"] if values else None

    title = _title(item["name"])
    printed = re.search(r"(\d{4})$", title)
    year = int(printed[1] if printed else value("dc.date.act_year") or 0)
    if not printed:
        title = f"{title}, {year}"
    slug, cite_as, aliases = KNOWN.get(title, (_slug(title, year), re.sub(r"^The ", "", title), ()))
    number = value("dc.identifier.act_number")
    return CatalogEntry(
        id=slug,
        title=title,
        cite_as=cite_as,
        aliases=aliases,
        act_number=f"{number} of {value('dc.date.act_year')}" if number else None,
        year=year,
        status=ActStatus.REPEALED if slug in REPEALED else status,
        in_force_from=_date(value("dc.date.enforcement_date")),
        repealed_on=REPEALED.get(slug),
        item=item["uuid"],
        files=_english_files(item["uuid"]),
    )


def _with_plain_names(entries: list[CatalogEntry]) -> list[CatalogEntry]:
    """Adds the name without "The", "Indian" and the year, unless two Acts share it."""

    def names(entry: CatalogEntry) -> list[str]:
        name = re.sub(r"^The |,? \d{4}$", "", entry.title)
        return list(dict.fromkeys([name, name.removeprefix("Indian ")]))

    shared = Counter(name.lower() for entry in entries for name in names(entry))
    named = []
    for entry in entries:
        plain = [name for name in names(entry) if shared[name.lower()] == 1]
        aliases = dict.fromkeys([*entry.aliases, *plain])
        aliases.pop(entry.cite_as, None)
        named.append(entry.model_copy(update={"aliases": tuple(aliases)}))
    return named


def main() -> None:
    todo = [(item, ActStatus.IN_FORCE) for item in _items(ACTS)]
    todo += [(item, ActStatus.NOT_YET_IN_FORCE) for item in _items(NOT_ENFORCED)]
    with ThreadPoolExecutor(4) as pool:
        entries = list(pool.map(lambda pair: _entry(*pair), todo))
    entries.append(INCOME_TAX)
    for extra in EXTRA:
        prefix = str(extra["file"])
        files = tuple(f for f in _english_files(str(extra["item"])) if f.startswith(prefix))
        fields = {key: value for key, value in extra.items() if key != "file"}
        entries.append(CatalogEntry.model_validate({**fields, "files": files}))
    entries = sorted(_with_plain_names(entries), key=lambda entry: entry.id)
    ids = [entry.id for entry in entries]
    if repeated := {i for i in ids if ids.count(i) > 1}:
        raise SystemExit(f"Two Acts share an id: {sorted(repeated)}")
    rows = [entry.model_dump(mode="json", exclude_defaults=True) for entry in entries]
    CATALOG.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(f"Listed {len(entries)} Acts.")


if __name__ == "__main__":
    main()
