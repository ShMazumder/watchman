from __future__ import annotations

import asyncio

from watchman.seats import SeatCandidate, parse_seat_label, pick_adjacent_seats, select_adjacent_seats


def test_parse_seat_label() -> None:
    assert parse_seat_label("H7") == ("H", 7)
    assert parse_seat_label(" g12 ") == ("G", 12)
    assert parse_seat_label("AA-4") == ("AA", 4)
    assert parse_seat_label("VIP") is None
    assert parse_seat_label("12") is None


def test_pick_adjacent_seats_prefers_row_priority_and_contiguity() -> None:
    candidates = [
        SeatCandidate("F", 1, "F1", None),
        SeatCandidate("F", 2, "F2", None),
        SeatCandidate("H", 5, "H5", None),
        SeatCandidate("H", 7, "H7", None),  # gap at H6
        SeatCandidate("G", 10, "G10", None),
        SeatCandidate("G", 11, "G11", None),
    ]
    picked = pick_adjacent_seats(candidates, count=2, preferred_rows=["H", "G", "F"])
    assert [c.label for c in picked] == ["G10", "G11"]


def test_pick_adjacent_seats_falls_back_to_other_rows() -> None:
    candidates = [
        SeatCandidate("B", 3, "B3", None),
        SeatCandidate("B", 4, "B4", None),
    ]
    picked = pick_adjacent_seats(candidates, count=2, preferred_rows=["H", "G"])
    assert [c.label for c in picked] == ["B3", "B4"]


class _FakeSeatElement:
    def __init__(self, attr_id: str | None, text: str) -> None:
        self._attr_id = attr_id
        self._text = text
        self.clicked = False

    async def get_attribute(self, name: str) -> str | None:
        return self._attr_id if name == "data-seat-id" else None

    async def inner_text(self) -> str:
        return self._text

    async def click(self) -> None:
        self.clicked = True


class _FakeSeatLocator:
    def __init__(self, elements: list[_FakeSeatElement]) -> None:
        self._elements = elements

    async def count(self) -> int:
        return len(self._elements)

    def nth(self, index: int) -> _FakeSeatElement:
        return self._elements[index]


class _FakePage:
    def __init__(self, elements: list[_FakeSeatElement]) -> None:
        self._locator = _FakeSeatLocator(elements)

    def locator(self, selector: str) -> _FakeSeatLocator:
        return self._locator


def test_select_adjacent_seats_clicks_matching_dom_nodes() -> None:
    elements = [
        _FakeSeatElement("H4", "4"),
        _FakeSeatElement("H6", "6"),
        _FakeSeatElement(None, "G8"),
        _FakeSeatElement("G9", "9"),
    ]
    page = _FakePage(elements)

    chosen = asyncio.run(select_adjacent_seats(page, count=2, preferred_rows=["H", "G"]))

    assert chosen == ["G8", "G9"]
    assert elements[0].clicked is False
    assert elements[1].clicked is False
    assert elements[2].clicked is True
    assert elements[3].clicked is True
