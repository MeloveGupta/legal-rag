"""Finds the sections that a question is about."""

import re
from textwrap import shorten

from pramaan.contract import ProvisionRef, SearchHit, SearchResults
from pramaan.references import References, find_references
from pramaan.store import Found, Store

SNIPPET_LENGTH = 220
MOST_MATCHES = 5


def _named(store: Store, references: References) -> list[Found]:
    """The sections named in the question, each followed by its old or new counterparts."""
    found: dict[str, Found] = {}
    for unit in references.units:
        hits = store.units(unit)
        if len(hits) > MOST_MATCHES:
            # "Rule 1" of an Act with fifty sets of rules does not say which one is meant.
            continue
        for hit in hits:
            unit_id = hit.passage.unit_id
            found.setdefault(unit_id, hit)
            for mapping in store.mappings(unit_id):
                for other in (mapping.old_id, mapping.new_id):
                    if other and not f"{other}/".startswith(f"{unit_id}/"):
                        for counterpart in store.enclosing_unit(other):
                            found.setdefault(counterpart.passage.unit_id, counterpart)
    return list(found.values())


def search(store: Store, query: str, limit: int) -> list[Found]:
    references = find_references(query, store.acts())
    found = {hit.passage.unit_id: hit for hit in _named(store, references)}
    act_ids = [act.id for act in references.acts]
    for hit in store.keyword_search(query, act_ids, limit):
        found.setdefault(hit.passage.unit_id, hit)
    return list(found.values())[:limit]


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
                provision=ProvisionRef(
                    id=hit.passage.unit_id, label=hit.passage.label, heading=hit.passage.heading
                ),
                act_title=hit.act_title,
                snippet=_snippet(hit.passage.body, query),
            )
            for hit in search(store, query, limit)
        ),
    )
