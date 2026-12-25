"""Builds the pages people read from what the store returns."""

from textwrap import shorten

from pramaan.contract import (
    ActOutline,
    MappingResult,
    OutlineItem,
    ProvisionNode,
    ProvisionPage,
    ProvisionRef,
)
from pramaan.law import UNITS, Act, Provision, citation_label
from pramaan.store import Store, summarise

Path = tuple[Provision, ...]
OPENING_LENGTH = 80


def _paths(provisions: tuple[Provision, ...], above: Path = ()) -> list[Path]:
    found = []
    for provision in provisions:
        path = (*above, provision)
        found += [path, *_paths(provision.children, path)]
    return found


def _ref(act: Act, path: Path) -> ProvisionRef:
    return ProvisionRef(
        id=path[-1].id, label=citation_label(act.cite_as, path), heading=path[-1].heading
    )


def _opening(provision: Provision) -> str | None:
    if provision.heading or provision.kind not in UNITS or not provision.text:
        return None
    return shorten(provision.text, OPENING_LENGTH, placeholder="…")


def _outline_item(provision: Provision) -> OutlineItem:
    return OutlineItem(
        id=provision.id,
        kind=provision.kind,
        number=provision.number,
        heading=provision.heading,
        opening=_opening(provision),
        status=provision.status,
        children=tuple(_outline_item(child) for child in provision.children),
    )


def outline(store: Store, act_id: str) -> ActOutline | None:
    act = store.skeleton(act_id)
    if act is None:
        return None
    return ActOutline(
        act=summarise(act),
        act_number=act.act_number,
        source=act.source,
        contents=tuple(_outline_item(p) for p in act.provisions),
    )


def _node(act: Act, path: Path) -> ProvisionNode:
    provision = path[-1]
    return ProvisionNode(
        **provision.model_dump(exclude={"children", "missing_change"}),
        missing_change=next((p.missing_change for p in reversed(path) if p.missing_change), None),
        label=citation_label(act.cite_as, path),
        children=tuple(_node(act, (*path, child)) for child in provision.children),
    )


def _enclosing(act: Act, provision_id: str) -> tuple[list[Path], int] | None:
    """Finds the unit or container that holds a provision, among all the paths of its Act."""
    paths = _paths(act.provisions)
    for index, path in enumerate(paths):
        found = path[-1]
        inside = found.kind in UNITS and provision_id.startswith(f"{found.id}/")
        if found.id == provision_id or inside:
            return paths, index
    return None


def provision_page(store: Store, provision_id: str) -> ProvisionPage | None:
    """The whole section around a provision, because a clause alone can mislead."""
    act = store.skeleton(provision_id.split("/")[0])
    located = _enclosing(act, provision_id) if act else None
    if act is None or located is None:
        return None
    paths, index = located
    path = paths[index]
    provision = store.provision(path[-1].id)
    if provision is None or all(p.id != provision_id for p in provision.walk()):
        return None

    units = [p for p in paths if p[-1].kind in UNITS]
    position = units.index(path) if path in units else None
    return ProvisionPage(
        act=summarise(act),
        source=act.source,
        breadcrumbs=tuple(_ref(act, path[: depth + 1]) for depth in range(len(path) - 1)),
        provision=_node(act, (*path[:-1], provision)),
        previous=_ref(act, units[position - 1]) if position else None,
        next=(
            _ref(act, units[position + 1])
            if position is not None and position + 1 < len(units)
            else None
        ),
    )


def reference(store: Store, provision_id: str) -> ProvisionRef | None:
    page = provision_page(store, provision_id)
    if page is None:
        return None
    pending = [page.provision]
    while pending:
        node = pending.pop()
        if node.id == provision_id:
            return ProvisionRef(id=node.id, label=node.label, heading=node.heading)
        pending += node.children
    return None


def mapping_results(store: Store, provision_id: str) -> list[MappingResult]:
    return [
        MappingResult(
            mapping=mapping,
            old=reference(store, mapping.old_id) if mapping.old_id else None,
            new=reference(store, mapping.new_id) if mapping.new_id else None,
        )
        for mapping in store.mappings(provision_id)
    ]
