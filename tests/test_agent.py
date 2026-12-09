from __future__ import annotations

import asyncio
from typing import Any

from watchman import agent


class _FakeButton:
    def __init__(self, name: str, visible: bool = True, clicks: list[str] | None = None) -> None:
        self.name = name
        self._visible = visible
        self._clicks = clicks if clicks is not None else []
        self.first = self

    async def is_visible(self) -> bool:
        return self._visible

    async def click(self) -> None:
        self._clicks.append(self.name)

    def or_(self, other: "_FakeButton") -> "_FakeButton":
        return self


class _FakeContext:
    def __init__(self) -> None:
        self.pages: list[Any] = []

    def on(self, event: str, handler: Any) -> None:
        return None


class _FakePage:
    def __init__(self, *, visible_after_polls: int = 0) -> None:
        self.url = "https://ticket.cineplexbd.com/checkout"
        self.clicks: list[str] = []
        self.reloads = 0
        self.gotos: list[str] = []
        self._polls = 0
        self._visible_after_polls = visible_after_polls

    async def goto(self, url: str, wait_until: str = "domcontentloaded") -> None:
        self.gotos.append(url)

    async def reload(self, wait_until: str = "domcontentloaded") -> None:
        self.reloads += 1

    async def wait_for_selector(self, selector: str, timeout: int = 15000) -> None:
        return None

    async def wait_for_timeout(self, ms: int) -> None:
        return None

    def get_by_text(self, text: str, exact: bool = False) -> _FakeButton:
        if text == "Avengers: Doomsday":
            visible = self._polls >= self._visible_after_polls
            self._polls += 1
            return _FakeButton(text, visible=visible, clicks=self.clicks)
        return _FakeButton(text, visible=True, clicks=self.clicks)

    def get_by_role(self, role: str, name: str, exact: bool = False) -> _FakeButton:
        return _FakeButton(f"{role}:{name}", visible=True, clicks=self.clicks)


def test_execute_booking_flow_stops_at_checkout_and_alerts(monkeypatch) -> None:
    alerts_sent: list[dict[str, Any]] = []

    async def fake_select(page, count, preferred_rows, available_selector, seat_id_attr):
        return ["H7", "H8"]

    async def fake_alert(config, seats, checkout_url, status=""):
        alerts_sent.append({"seats": seats, "url": checkout_url, "status": status})

    monkeypatch.setattr(agent, "select_adjacent_seats", fake_select)
    monkeypatch.setattr(agent, "send_rich_seat_alert", fake_alert)

    page = _FakePage(visible_after_polls=1)
    ctx = _FakeContext()
    config = {
        "booking_url": "https://ticket.cineplexbd.com/home",
        "movie_title": "Avengers: Doomsday",
        "branch": "Bashundhara Shopping Mall",
        "date_text": "18 Dec",
        "showtime": "07:00 PM",
        "seat_count": 2,
        "preferred_rows": ["H", "G"],
        "poll_interval_sec": 0.01,
        "seat_available_selector": ".seat.available",
        "seat_id_attribute": "data-seat-id",
    }

    picked = asyncio.run(agent.execute_booking_flow(page, ctx, config))

    assert picked == ["H7", "H8"]
    assert page.reloads == 1
    assert page.clicks == [
        "Avengers: Doomsday",
        "Bashundhara Shopping Mall",
        "18 Dec",
        "07:00 PM",
        "button:Continue",
    ]
    assert alerts_sent == [
        {
            "seats": ["H7", "H8"],
            "url": "https://ticket.cineplexbd.com/checkout",
            "status": "SEATS HELD — COMPLETE PAYMENT",
        }
    ]


def test_execute_booking_flow_manual_fallback_when_no_adjacent_seats(monkeypatch) -> None:
    alerts_sent: list[dict[str, Any]] = []

    async def fake_select(page, count, preferred_rows, available_selector, seat_id_attr):
        return []

    async def fake_alert(config, seats, checkout_url, status=""):
        alerts_sent.append({"seats": seats, "url": checkout_url, "status": status})

    monkeypatch.setattr(agent, "select_adjacent_seats", fake_select)
    monkeypatch.setattr(agent, "send_rich_seat_alert", fake_alert)

    page = _FakePage(visible_after_polls=0)
    ctx = _FakeContext()
    config = {
        "booking_url": "https://ticket.cineplexbd.com/home",
        "movie_title": "Avengers: Doomsday",
        "branch": "Bashundhara Shopping Mall",
        "date_text": "18 Dec",
        "showtime": "07:00 PM",
        "seat_count": 2,
        "preferred_rows": ["H", "G"],
        "poll_interval_sec": 0.01,
        "seat_available_selector": ".seat.available",
        "seat_id_attribute": "data-seat-id",
    }

    picked = asyncio.run(agent.execute_booking_flow(page, ctx, config))

    assert picked == []
    assert "button:Continue" not in page.clicks
    assert alerts_sent == [
        {
            "seats": [],
            "url": "https://ticket.cineplexbd.com/checkout",
            "status": "SHOW OPEN — PICK SEATS MANUALLY",
        }
    ]


def test_execute_alert_only_flow_alerts_without_clicking_or_selecting_seats(monkeypatch) -> None:
    alerts_sent: list[dict[str, Any]] = []

    async def fake_alert(config, seats, checkout_url, status=""):
        alerts_sent.append({"seats": seats, "url": checkout_url, "status": status})

    monkeypatch.setattr(agent, "send_rich_seat_alert", fake_alert)

    page = _FakePage(visible_after_polls=2)
    config = {
        "booking_url": "https://ticket.cineplexbd.com/home",
        "movie_title": "Avengers: Doomsday",
        "branch": "Bashundhara Shopping Mall",
        "date_text": "18 Dec",
        "showtime": "07:00 PM",
        "poll_interval_sec": 0.01,
    }

    asyncio.run(agent.execute_alert_only_flow(page, config))

    assert page.reloads == 2
    assert page.clicks == []
    assert alerts_sent == [
        {
            "seats": [],
            "url": "https://ticket.cineplexbd.com/checkout",
            "status": "MOVIE LIVE — BOOK IN BROWSER",
        }
    ]


class _FakeBodyLocator:
    def __init__(self, messages: list[str]) -> None:
        self.messages = messages
        self.calls = 0

    async def inner_text(self, timeout: int = 2000) -> str:
        index = min(self.calls, len(self.messages) - 1)
        self.calls += 1
        return self.messages[index]


class _FakeIframeLocator:
    async def count(self) -> int:
        return 0


class _FakeChallengePage:
    def __init__(self, messages: list[str]) -> None:
        self.body = _FakeBodyLocator(messages)

    def locator(self, selector: str):
        if selector == "body":
            return self.body
        return _FakeIframeLocator()


def test_wait_if_cloudflare_challenged_waits_until_verification_clears() -> None:
    page = _FakeChallengePage(["Just a moment...", "Welcome"])

    asyncio.run(
        agent.wait_if_cloudflare_challenged(
            page, timeout_sec=1, poll_interval_sec=0.001, prompt_after_sec=0.5
        )
    )

    assert page.body.calls >= 2


def test_wait_if_cloudflare_challenged_times_out_without_reloading() -> None:
    page = _FakeChallengePage(["Just a moment..."])

    import pytest

    with pytest.raises(agent.CloudflareChallengeTimeout):
        asyncio.run(
            agent.wait_if_cloudflare_challenged(
                page, timeout_sec=0.01, poll_interval_sec=0.001, prompt_after_sec=0.005
            )
        )


def test_cloudflare_hard_block_is_not_treated_as_a_retryable_challenge() -> None:
    page = _FakeChallengePage(["Error 1020: You have been blocked"])

    import pytest

    with pytest.raises(agent.CloudflareAccessBlocked):
        asyncio.run(agent.wait_if_cloudflare_challenged(page))
