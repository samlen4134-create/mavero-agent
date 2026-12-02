"""Tiny JSON memory store. Files live in the repo, so git is the audit log."""

from __future__ import annotations

import json
import os
import tempfile

from . import config

HISTORY = "data/history.json"
OUTBOX = "data/outbox.json"
REPLIED = "data/replied.json"

MAX_HISTORY = 500


def load(relative: str, default: dict | None = None) -> dict:
    file_path = config.path(relative)
    if not file_path.exists():
        return default if default is not None else {}
    with open(file_path, encoding="utf-8") as fh:
        return json.load(fh)


def save(relative: str, data: dict) -> None:
    file_path = config.path(relative)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=str(file_path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp_path, file_path)
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


def write_text(relative: str, text: str) -> None:
    file_path = config.path(relative)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(text, encoding="utf-8")


def trim_history(history: dict) -> dict:
    posts = history.get("posts", [])
    if len(posts) > MAX_HISTORY:
        history["posts"] = posts[-MAX_HISTORY:]
    return history
