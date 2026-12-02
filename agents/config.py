"""Configuration loading. Secrets always come from environment variables."""

from __future__ import annotations

import os
import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent


def env(name: str) -> str | None:
    """Return an env var, treating an empty string as 'not set'.

    GitHub Actions passes an empty string for an unset repository variable,
    so `os.getenv` alone would silently override config defaults.
    """
    value = os.getenv(name)
    return value if value not in (None, "") else None


def _bool(value, default: bool) -> bool:
    if value is None:
        return bool(default)
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def load() -> dict:
    with open(ROOT / "config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh) or {}

    cfg["graph_version"] = env("GRAPH_VERSION") or cfg.get("graph_version", "v27.0")
    cfg.setdefault("timezone", "Asia/Dhaka")

    posting = cfg.setdefault("posting", {})
    posting["dry_run"] = _bool(env("DRY_RUN"), posting.get("dry_run", True))

    ai = cfg.setdefault("ai", {})
    ai["model"] = env("GEMINI_MODEL") or ai.get("model", "gemini-3.5-flash-lite")
    ai.setdefault("language", "en")

    cfg.setdefault("reply", {})
    cfg.setdefault("analytics", {})
    cfg.setdefault("ads", {})
    cfg.setdefault("brand", {})
    return cfg


def pages(cfg: dict) -> list[dict]:
    """Validate and return the configured pages."""
    configured = cfg.get("pages") or []
    if not configured:
        raise SystemExit("[config] No pages configured in config.yaml")

    override = env("FB_PAGE_ID")
    if override:
        configured[0]["id"] = override

    for page in configured:
        page_id = str(page.get("id", ""))
        if not page_id or page_id.startswith("REPLACE"):
            raise SystemExit(
                "[config] Set a real numeric page id in config.yaml "
                f"(page: {page.get('name', '?')}), or set the FB_PAGE_ID variable."
            )
    return configured


def path(relative: str) -> pathlib.Path:
    return ROOT / relative
