"""Checks a parsed Act must pass before it is loaded."""

from collections import Counter

from pramaan.law import UNITS, Act, ProvisionKind, ProvisionStatus

_NUMBERED_UNITS = {ProvisionKind.SECTION, ProvisionKind.ARTICLE}


def find_problems(act: Act) -> list[str]:
    """Returns one plain sentence per problem. An empty list means the Act can be loaded."""
    problems: list[str] = []
    # Schedules may number their own sections, so only the body is compared with the contents.
    body = [p for top in act.provisions if top.kind != ProvisionKind.SCHEDULE for p in top.walk()]
    numbers = [p.number for p in body if p.kind in _NUMBERED_UNITS and p.number]

    if not act.printed_contents:
        problems.append("The Act has no printed contents list to check against.")
    else:
        printed = Counter(entry.number for entry in act.printed_contents)
        parsed = Counter(numbers)
        for number in (printed - parsed).elements():
            problems.append(f"{number} is in the printed contents but was not parsed.")
        for number in (parsed - printed).elements():
            problems.append(f"{number} was parsed but is not in the printed contents.")
        if printed == parsed and [e.number for e in act.printed_contents] != numbers:
            problems.append("Sections are not in the order of the printed contents.")

    last_page = 1
    for provision in act.walk():
        if provision.pdf_page < last_page:
            problems.append(f"{provision.id} is on an earlier page than the provision before it.")
        last_page = provision.pdf_page
        live = provision.status in {ProvisionStatus.IN_FORCE, ProvisionStatus.NOT_YET_IN_FORCE}
        if provision.kind in UNITS and live and not any(p.text.strip() for p in provision.walk()):
            problems.append(f"{provision.id} has no text.")
    return problems
