from __future__ import annotations

import asyncio
import html
import os
import platform
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from typing import Any


def _play_sound_sync(sound_file: str | None = None, repeats: int = 3, gap_sec: float = 0.6) -> None:
    """Play an alert sound synchronously with OS-aware fallbacks."""
    system = platform.system().lower()

    for idx in range(repeats):
        played = False
        if sound_file and os.path.exists(sound_file):
            if system == "darwin" and shutil.which("afplay"):
                subprocess.run(["afplay", sound_file], check=False)
                played = True
            elif system == "linux":
                for player in ("paplay", "ffplay", "aplay"):
                    if shutil.which(player):
                        cmd = (
                            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", sound_file]
                            if player == "ffplay"
                            else [player, sound_file]
                        )
                        subprocess.run(cmd, check=False)
                        played = True
                        break
            elif system == "windows":
                try:
                    import winsound

                    winsound.PlaySound(sound_file, winsound.SND_FILENAME)
                    played = True
                except Exception:
                    pass

        if not played:
            if system == "darwin":
                default_chime = "/System/Library/Sounds/Glass.aiff"
                if os.path.exists(default_chime) and shutil.which("afplay"):
                    subprocess.run(["afplay", default_chime], check=False)
                else:
                    print("\a", end="", flush=True)
            elif system == "windows":
                try:
                    import winsound

                    winsound.Beep(1046, 350)
                except Exception:
                    print("\a", end="", flush=True)
            else:
                for player in ("paplay", "canberra-gtk-play"):
                    if shutil.which(player):
                        args = (
                            [player, "/usr/share/sounds/freedesktop/stereo/complete.oga"]
                            if player == "paplay"
                            else [player, "-i", "complete"]
                        )
                        subprocess.run(args, check=False)
                        break
                else:
                    print("\a", end="", flush=True)

        if idx < repeats - 1:
            time.sleep(gap_sec)


def _send_telegram_html_sync(token: str, chat_id: str, html_text: str) -> None:
    """Send an HTML-formatted message to Telegram Bot API."""
    if not token or not chat_id:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode(
        {
            "chat_id": chat_id,
            "text": html_text,
            "parse_mode": "HTML",
            "disable_web_page_preview": "true",
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    with urllib.request.urlopen(req, timeout=8) as resp:
        resp.read()


def format_telegram_alert_html(
    config: dict[str, Any],
    seats: list[str],
    checkout_url: str,
    status: str = "SEATS HELD — PAY NOW",
) -> str:
    """Build an HTML-escaped Telegram message payload with showtime and seat details."""
    movie = html.escape(str(config["movie_title"]))
    branch = html.escape(str(config["branch"]))
    date_str = html.escape(str(config["date_text"]))
    showtime = html.escape(str(config["showtime"]))
    seats_str = html.escape(", ".join(seats)) if seats else "Manual selection needed"
    safe_url = html.escape(checkout_url, quote=True)
    safe_status = html.escape(status)

    return (
        f"🎟️ <b>{safe_status}</b>\n"
        f"<b>Movie:</b> {movie}\n"
        f"<b>Branch:</b> {branch}\n"
        f"<b>Date &amp; Time:</b> {date_str} • <b>{showtime}</b>\n"
        f"<b>Seats:</b> <code>{seats_str}</code>\n"
        f"<b>Checkout:</b> <a href=\"{safe_url}\">Open Browser Tab</a>\n"
        f"<i>Complete payment manually before the seat hold timer expires.</i>"
    )


async def send_rich_seat_alert(
    config: dict[str, Any],
    seats: list[str],
    checkout_url: str,
    status: str = "SEATS HELD — PAY NOW",
) -> None:
    """Print console alert, play desktop chime, and send HTML Telegram alert concurrently."""
    console_msg = (
        f"[{status}] {config['movie_title']} | {config['branch']} | "
        f"{config['date_text']} @ {config['showtime']} | Seats: {', '.join(seats) or 'N/A'} | {checkout_url}"
    )
    print(f"\n{console_msg}\n")

    telegram_html = format_telegram_alert_html(config, seats, checkout_url, status=status)

    results = await asyncio.gather(
        asyncio.to_thread(_play_sound_sync, config.get("alert_sound_path") or None, 3, 0.5),
        asyncio.to_thread(
            _send_telegram_html_sync,
            str(config.get("telegram_bot_token", "")),
            str(config.get("telegram_chat_id", "")),
            telegram_html,
        ),
        return_exceptions=True,
    )

    for idx, result in enumerate(results):
        if isinstance(result, Exception):
            channel = "Sound alert" if idx == 0 else "Telegram alert"
            print(f"{channel} failed: {result}")
