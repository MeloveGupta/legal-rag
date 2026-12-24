"""Finds the sections that a question is about."""

import re
from textwrap import shorten
from typing import NamedTuple

from pramaan.contract import FoundBy, ProvisionRef, SearchHit, SearchResults
from pramaan.references import References, find_references
from pramaan.store import Found, Store

SNIPPET_LENGTH = 220
MOST_MATCHES = 5


class Hit(NamedTuple):
    found: Found
    found_by: tuple[FoundBy, ...]
    score: float
    """1 for a section that the question names. Others are relative to the best match."""


def _named(store: Store, references: References) -> dict[str, tuple[Found, FoundBy]]:
    """The sections named in the question, each followed by its old or new counterparts."""
    found: dict[str, tuple[Found, FoundBy]] = {}
    for unit in references.units:
        hits = store.units(unit)
        if len(hits) > MOST_MATCHES:
            # "Rule 1" of an Act with fifty sets of rules does not say which one is meant.
            continue
        for hit in hits:
            unit_id = hit.passage.unit_id
            found[unit_id] = (hit, "direct")
            for mapping in store.mappings(unit_id):
                for other in (mapping.old_id, mapping.new_id):
                    if other and not f"{other}/".startswith(f"{unit_id}/"):
                        for counterpart in store.enclosing_unit(other):
                            found.setdefault(counterpart.passage.unit_id, (counterpart, "mapping"))
    return found


def search(store: Store, query: str, limit: int) -> list[Hit]:
    references = find_references(query, store.acts())
    named = _named(store, references)
    act_ids = [act.id for act in references.acts]
    by_keyword = {hit.passage.unit_id: hit for hit in store.keyword_search(query, act_ids, limit)}
    best = max((hit.score for hit in by_keyword.values()), default=1.0)
    hits = [
        Hit(found, (way, "keyword") if unit_id in by_keyword else (way,), 1.0)
        for unit_id, (found, way) in named.items()
    ]
    hits += [
        Hit(hit, ("keyword",), hit.score / best)
        for unit_id, hit in by_keyword.items()
        if unit_id not in named
    ]
    return hits[:limit]


def reference_to(hit: Hit) -> ProvisionRef:
    passage = hit.found.passage
    return ProvisionRef(id=passage.unit_id, label=passage.label, heading=passage.heading)


def _snippet(body: str, query: str) -> str:
    """The part of a passage that starts at the first line sharing a word with the query."""
    stems = {word[:5].lower() for word in re.findall(r"\w{4,}", query)}
    lines = body.split("\n")
    start = next(
        (
            index
            for index, line in enumerate(lines)
            if stems & {word[:5].lower() for word in re.findall(r"\w{4,}", line)}
        ),
        0,
    )
    return shorten(" ".join(lines[start:]), SNIPPET_LENGTH, placeholder="…")


def search_results(store: Store, query: str, limit: int) -> SearchResults:
    return SearchResults(
        query=query,
        hits=tuple(
            SearchHit(
                provision=reference_to(hit),
                act_title=hit.found.act_title,
                snippet=_snippet(hit.found.passage.body, query),
            )
            for hit in search(store, query, limit)
        ),
    )
