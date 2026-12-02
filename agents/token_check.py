"""Health check for the Facebook token(s).

Run weekly. Exits non-zero when a token breaks or is about to expire, so
GitHub emails you before the scheduled agents start failing.
"""

from __future__ import annotations

import datetime as dt
import sys

import requests

from . import config
from .graph import Graph, GraphError


def token_expiry_days(user_token: str) -> float | None:
    app_id = config.env("APP_ID")
    app_secret = config.env("APP_SECRET")
    if not app_id or not app_secret:
        return None
    resp = requests.get(
        "https://graph.facebook.com/debug_token",
        params={"input_token": user_token, "access_token": f"{app_id}|{app_secret}"},
        timeout=30,
    )
    if not resp.ok:
        print(f"[token-check] debug_token failed: {resp.text[:200]}")
        return None
    data = resp.json().get("data", {})
    expires_at = int(data.get("expires_at") or 0)
    if expires_at == 0:
        print("[token-check] Token does not expire.")
        return None
    days = (dt.datetime.fromtimestamp(expires_at, dt.timezone.utc) - dt.datetime.now(dt.timezone.utc)).days
    print(f"[token-check] Token expires in {days} day(s).")
    return float(days)


def main() -> None:
    cfg = config.load()
    user = Graph(version=cfg["graph_version"])

    me = user.me()
    print(f"[token-check] User token OK: {me.get('name')} (id {me.get('id')})")

    failed = False
    for page in config.pages(cfg):
        try:
            token = user.page_token(page["id"])
            info = Graph(token, cfg["graph_version"]).get(page["id"], fields="id,name")
            print(f"[token-check] Page OK: {info.get('name')} (id {info.get('id')}), token length {len(token)}")
        except GraphError as exc:
            failed = True
            print(f"[token-check] Page FAILED ({page.get('name')}): {exc}")

    days = token_expiry_days(user.token)
    if days is not None and days < 7:
        failed = True
        print("[token-check] WARNING: token expires in less than 7 days. Regenerate it now.")

    if failed:
        sys.exit(1)
    print("[token-check] All good.")


if __name__ == "__main__":
    try:
        main()
    except (GraphError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
