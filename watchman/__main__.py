from __future__ import annotations

import argparse
import asyncio
import sys
from typing import Any

from playwright.async_api import TimeoutError as PlaywrightTimeout

from watchman.agent import run_booking_agent
from watchman.alerts import send_rich_seat_alert
from watchman.config import load_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="watchman",
        description="Star Cineplex ticket watcher and pre-payment seat reservation agent.",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Path to JSON config file (defaults to ./config.json if present).",
    )
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Path to .env file for TG_BOT_TOKEN, TG_CHAT_ID, ALERT_SOUND_PATH (default: .env).",
    )
    parser.add_argument("--movie", dest="movie_title", help="Target movie title to watch for.")
    parser.add_argument("--branch", help="Cineplex branch name (e.g. Bashundhara Shopping Mall).")
    parser.add_argument("--date", dest="date_text", help="Target date label (e.g. '18 Dec').")
    parser.add_argument("--showtime", help="Target showtime label (e.g. '07:00 PM').")
    parser.add_argument("--seats", dest="seat_count", type=int, help="Number of adjacent seats to select.")
    parser.add_argument(
        "--rows",
        help="Comma-separated preferred rows in priority order (e.g. H,G,I,F).",
    )
    parser.add_argument(
        "--poll-interval",
        dest="poll_interval_sec",
        type=float,
        help="Seconds between portal checks while waiting for movie listing.",
    )
    parser.add_argument(
        "--login",
        action="store_true",
        help="Open the portal in the persistent browser profile to sign in and cache cookies.",
    )
    parser.add_argument(
        "--alert-only",
        action="store_true",
        help="Watch for the target movie without logging in or selecting seats, then alert and exit.",
    )
    parser.add_argument(
        "--test-alert",
        action="store_true",
        help="Send a sample desktop sound + Telegram notification without launching the browser.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.login and args.alert_only:
        parser.error("--login and --alert-only cannot be used together.")

    overrides: dict[str, Any] = {
        "movie_title": args.movie_title,
        "branch": args.branch,
        "date_text": args.date_text,
        "showtime": args.showtime,
        "seat_count": args.seat_count,
        "poll_interval_sec": args.poll_interval_sec,
    }
    if args.rows is not None:
        overrides["preferred_rows"] = [r.strip().upper() for r in args.rows.split(",") if r.strip()]

    config = load_config(config_path=args.config, env_path=args.env_file, overrides=overrides)

    if args.test_alert:
        asyncio.run(
            send_rich_seat_alert(
                config,
                seats=["H7", "H8"],
                checkout_url=config["booking_url"],
                status="TEST ALERT — WATCHMAN READY",
            )
        )
        return 0

    try:
        asyncio.run(run_booking_agent(config, login_only=args.login, alert_only=args.alert_only))
        return 0
    except PlaywrightTimeout as err:
        print(f"Flow timed out waiting for an element: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped by user.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
