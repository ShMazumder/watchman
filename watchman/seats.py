from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from watchman.config import DEFAULT_SEAT_ID_ATTR, DEFAULT_SEAT_SELECTOR

_SEAT_LABEL_RE = re.compile(r"^([A-Za-z]+)-?(\d+)$")


@dataclass(frozen=True)
class SeatCandidate:
    row: str
    col: int
    label: str
    handle: Any


def parse_seat_label(label: str) -> tuple[str, int] | None:
    """Parse a seat label such as 'H7' or 'AA-12' into (ROW, COL)."""
    cleaned = label.strip()
    match = _SEAT_LABEL_RE.match(cleaned)
    if not match:
        return None
    row, col_str = match.groups()
    return row.upper(), int(col_str)


def pick_adjacent_seats(
    candidates: list[SeatCandidate],
    count: int,
    preferred_rows: list[str],
) -> list[SeatCandidate]:
    """
    Choose `count` contiguous seats in `preferred_rows` order, falling back
    to any remaining rows in alphabetical order.
    """
    if count < 1 or len(candidates) < count:
        return []

    by_row: dict[str, list[SeatCandidate]] = {}
    for candidate in candidates:
        by_row.setdefault(candidate.row, []).append(candidate)

    normalized_preferred = [r.strip().upper() for r in preferred_rows if r.strip()]
    search_order = normalized_preferred + [
        row for row in sorted(by_row.keys()) if row not in normalized_preferred
    ]

    for row in search_order:
        seats = sorted(by_row.get(row, []), key=lambda s: s.col)
        for idx in range(len(seats) - count + 1):
            block = seats[idx : idx + count]
            if all(block[j + 1].col - block[j].col == 1 for j in range(count - 1)):
                return block
    return []


async def select_adjacent_seats(
    page: Any,
    count: int,
    preferred_rows: list[str],
    available_selector: str = DEFAULT_SEAT_SELECTOR,
    seat_id_attr: str = DEFAULT_SEAT_ID_ATTR,
) -> list[str]:
    """
    Inspect the live DOM for available seat elements and click `count`
    adjacent seats in preferred rows.
    """
    seat_locator = page.locator(available_selector)
    total = await seat_locator.count()
    if total < count:
        return []

    candidates: list[SeatCandidate] = []
    for i in range(total):
        el = seat_locator.nth(i)
        raw_label = (await el.get_attribute(seat_id_attr)) or (await el.inner_text())
        label = (raw_label or "").strip()
        parsed = parse_seat_label(label)
        if parsed is None:
            continue
        row, col = parsed
        candidates.append(SeatCandidate(row=row, col=col, label=label, handle=el))

    chosen_candidates = pick_adjacent_seats(candidates, count=count, preferred_rows=preferred_rows)
    chosen_labels: list[str] = []
    for candidate in chosen_candidates:
        await candidate.handle.click()
        chosen_labels.append(candidate.label)
    return chosen_labels
