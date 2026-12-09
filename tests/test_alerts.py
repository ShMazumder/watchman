from __future__ import annotations

import asyncio
import urllib.parse
from unittest.mock import MagicMock

from watchman import alerts


def test_format_telegram_alert_html_escapes_special_chars() -> None:
    config = {
        "movie_title": "Tom & Jerry <Live>",
        "branch": "SKS Tower & Hall",
        "date_text": "18 Dec",
        "showtime": "07:00 PM",
    }
    html_text = alerts.format_telegram_alert_html(
        config,
        seats=["H7", "H8"],
        checkout_url='https://ticket.cineplexbd.com/checkout?a=1&b="2"',
        status="SEATS HELD — COMPLETE PAYMENT",
    )

    assert "Tom &amp; Jerry &lt;Live&gt;" in html_text
    assert "SKS Tower &amp; Hall" in html_text
    assert "<code>H7, H8</code>" in html_text
    assert 'href="https://ticket.cineplexbd.com/checkout?a=1&amp;b=&quot;2&quot;"' in html_text


def test_send_telegram_html_sync_posts_expected_payload(monkeypatch) -> None:
    captured = {}

    class DummyResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"ok":true}'

    def fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["data"] = urllib.parse.parse_qs(req.data.decode("utf-8"))
        captured["timeout"] = timeout
        return DummyResp()

    monkeypatch.setattr(alerts.urllib.request, "urlopen", fake_urlopen)
    alerts._send_telegram_html_sync("bot123", "chat456", "<b>Hello</b>")

    assert captured["url"] == "https://api.telegram.org/botbot123/sendMessage"
    assert captured["data"]["chat_id"] == ["chat456"]
    assert captured["data"]["parse_mode"] == ["HTML"]
    assert captured["data"]["text"] == ["<b>Hello</b>"]
    assert captured["timeout"] == 8


def test_send_rich_seat_alert_handles_channel_failures(monkeypatch, capsys) -> None:
    monkeypatch.setattr(alerts, "_play_sound_sync", MagicMock(side_effect=RuntimeError("no audio")))
    monkeypatch.setattr(alerts, "_send_telegram_html_sync", MagicMock(side_effect=OSError("offline")))

    config = {
        "movie_title": "Test Movie",
        "branch": "Bashundhara Shopping Mall",
        "date_text": "18 Dec",
        "showtime": "07:00 PM",
        "telegram_bot_token": "tok",
        "telegram_chat_id": "cid",
    }

    asyncio.run(alerts.send_rich_seat_alert(config, seats=[], checkout_url="https://ticket.cineplexbd.com/home"))
    output = capsys.readouterr().out
    assert "Sound alert failed: no audio" in output
    assert "Telegram alert failed: offline" in output
