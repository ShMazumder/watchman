from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULT_BOOKING_URL = "https://ticket.cineplexbd.com/home"
DEFAULT_USER_DATA_DIR = "./cineplex_profile"
DEFAULT_SEAT_SELECTOR = "[data-seat-status='available'], .seat.available"
DEFAULT_SEAT_ID_ATTR = "data-seat-id"

DEFAULT_CONFIG: dict[str, Any] = {
     "login_url": (
        "https://starcineplex.com/sign-up?returnTo=%2Ftickets"
    ),
    "booking_url": "https://starcineplex.com/tickets",
    "user_data_dir": "./cineplex_profile",
    # "booking_url": DEFAULT_BOOKING_URL,
    "user_data_dir": DEFAULT_USER_DATA_DIR,
    "movie_title": "Avengers: Doomsday",
    "branch": "Bashundhara Shopping Mall",
    "date_text": "18 Dec",
    "showtime": "07:00 PM",
    "seat_count": 2,
    "preferred_rows": ["H", "G", "I", "F"],
    "poll_interval_sec": 30,
    "cloudflare_wait_timeout_sec": 45,
    "seat_available_selector": DEFAULT_SEAT_SELECTOR,
    "seat_id_attribute": DEFAULT_SEAT_ID_ATTR,
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "alert_sound_path": "",
}


def load_dotenv_file(env_path: str | Path = ".env") -> None:
    """Load simple KEY=VALUE pairs from a .env file into os.environ if unset."""
    path = Path(env_path)
    if not path.is_file():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def load_config(
    config_path: str | Path | None = None,
    env_path: str | Path = ".env",
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build runtime configuration from defaults, optional JSON config file,
    environment variables, and explicit CLI/caller overrides.
    """
    load_dotenv_file(env_path)

    config: dict[str, Any] = {
        **DEFAULT_CONFIG,
        "preferred_rows": list(DEFAULT_CONFIG["preferred_rows"]),
    }

    resolved_config_path = Path(config_path) if config_path else Path("config.json")
    if config_path is not None and not resolved_config_path.is_file():
        raise FileNotFoundError(f"Config file not found: {resolved_config_path}")

    if resolved_config_path.is_file():
        file_data = json.loads(resolved_config_path.read_text(encoding="utf-8"))
        if not isinstance(file_data, dict):
            raise ValueError("Config JSON must contain a top-level object.")
        for key, value in file_data.items():
            if value is not None:
                config[key] = value

    env_mappings = {
        "TG_BOT_TOKEN": "telegram_bot_token",
        "TG_CHAT_ID": "telegram_chat_id",
        "ALERT_SOUND_PATH": "alert_sound_path",
        "CINEPLEX_BOOKING_URL": "booking_url",
        "CINEPLEX_USER_DATA_DIR": "user_data_dir",
    }
    for env_key, cfg_key in env_mappings.items():
        env_val = os.getenv(env_key)
        if env_val:
            config[cfg_key] = env_val

    if overrides:
        for key, value in overrides.items():
            if value is not None:
                config[key] = value

    config["seat_count"] = int(config["seat_count"])
    config["poll_interval_sec"] = float(config["poll_interval_sec"])
    config["cloudflare_wait_timeout_sec"] = float(config["cloudflare_wait_timeout_sec"])
    config["preferred_rows"] = [str(r).strip().upper() for r in config["preferred_rows"] if str(r).strip()]

    if config["seat_count"] < 1:
        raise ValueError("seat_count must be at least 1.")
    if config["poll_interval_sec"] <= 0:
        raise ValueError("poll_interval_sec must be greater than 0.")
    if config["cloudflare_wait_timeout_sec"] <= 0:
        raise ValueError("cloudflare_wait_timeout_sec must be greater than 0.")

    return config
