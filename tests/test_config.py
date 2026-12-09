from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from watchman.config import load_config, load_dotenv_file


def test_load_dotenv_sets_missing_vars_without_overwriting(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        '# comment\nTG_BOT_TOKEN="tok_from_file"\nTG_CHAT_ID=12345\nALERT_SOUND_PATH=\'\'\n',
        encoding="utf-8",
    )
    monkeypatch.delenv("TG_BOT_TOKEN", raising=False)
    monkeypatch.setenv("TG_CHAT_ID", "existing_chat")

    load_dotenv_file(env_file)

    assert os.environ["TG_BOT_TOKEN"] == "tok_from_file"
    assert os.environ["TG_CHAT_ID"] == "existing_chat"


def test_load_config_merges_file_env_and_overrides(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg_file = tmp_path / "custom.json"
    cfg_file.write_text(
        json.dumps(
            {
                "movie_title": "Dune: Part Three",
                "seat_count": 3,
                "preferred_rows": ["g", "h"],
                "poll_interval_sec": 10,
            }
        ),
        encoding="utf-8",
    )
    env_file = tmp_path / ".env"
    env_file.write_text("TG_BOT_TOKEN=secret\nTG_CHAT_ID=999\n", encoding="utf-8")

    monkeypatch.delenv("TG_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TG_CHAT_ID", raising=False)

    cfg = load_config(
        config_path=cfg_file,
        env_path=env_file,
        overrides={"branch": "SKS Tower", "seat_count": 4},
    )

    assert cfg["movie_title"] == "Dune: Part Three"
    assert cfg["branch"] == "SKS Tower"
    assert cfg["seat_count"] == 4
    assert cfg["preferred_rows"] == ["G", "H"]
    assert cfg["telegram_bot_token"] == "secret"
    assert cfg["telegram_chat_id"] == "999"


def test_load_config_validation_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_config(config_path=tmp_path / "missing.json", env_path=tmp_path / ".env")

    with pytest.raises(ValueError):
        load_config(env_path=tmp_path / ".env", overrides={"seat_count": 0})

    with pytest.raises(ValueError):
        load_config(env_path=tmp_path / ".env", overrides={"poll_interval_sec": 0})
