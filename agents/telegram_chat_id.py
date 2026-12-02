"""Find the Telegram chat id for approval notifications.

Run locally or through the "Telegram Chat ID" workflow. It verifies the bot
token with getMe, then reads getUpdates to show every chat that has messaged
the bot.

The bot only sees chats after you open it and press Start (or send /start).
"""

from __future__ import annotations

import os
import sys

import requests


def _token() -> str:
    return (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()


def _chats(payload: dict) -> dict[str, str]:
    found: dict[str, str] = {}
    for update in payload.get("result", []):
        message = (
            update.get("message")
            or update.get("edited_message")
            or update.get("channel_post")
            or {}
        )
        chat = message.get("chat") or {}
        if chat.get("id") is None:
            continue
        name = chat.get("title") or chat.get("username") or chat.get("first_name") or ""
        found[str(chat["id"])] = name
    return found


def main() -> None:
    token = _token()
    if not token:
        print("TELEGRAM_BOT_TOKEN is not set.")
        print("Add it under Settings -> Secrets and variables -> Actions -> Secrets.")
        sys.exit(1)
    if "<" in token or ">" in token or " " in token:
        print("The token still has placeholder characters like <TOKEN>.")
        print("Copy the real token from @BotFather (it looks like 123456:ABCdef...).")
        sys.exit(1)

    try:
        me = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=30)
        info = me.json()
    except (requests.RequestException, ValueError) as exc:
        print(f"Could not reach Telegram: {exc}")
        print("If your network blocks api.telegram.org, this workflow still works on GitHub.")
        sys.exit(1)

    if not info.get("ok"):
        print(f"Token rejected: {info.get('description') or me.text[:200]}")
        print("Re-copy the token from @BotFather; make sure there are no spaces.")
        sys.exit(1)

    bot = info.get("result") or {}
    username = bot.get("username", "")
    print(f"Bot OK: @{username} ({bot.get('first_name', '')})")

    try:
        resp = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=30)
        payload = resp.json()
    except (requests.RequestException, ValueError) as exc:
        print(f"getUpdates failed: {exc}")
        sys.exit(1)

    if not payload.get("ok"):
        description = payload.get("description") or resp.text[:200]
        if payload.get("error_code") == 409:
            print("This bot has a webhook set, so getUpdates is disabled.")
            print("Clear it by opening this URL once in a browser:")
            print(f"https://api.telegram.org/bot{token}/deleteWebhook")
        else:
            print(f"getUpdates failed: {description}")
        sys.exit(1)

    chats = _chats(payload)
    if not chats:
        print("No chats yet. Telegram only reveals the chat after you message the bot.")
        print(f"1. Open https://t.me/{username}")
        print("2. Tap Start (or send /start)")
        print("3. Run this workflow again")
        return

    print("\nChat IDs:")
    for chat_id, name in chats.items():
        print(f"  {chat_id}  {name}")
    print("\nCopy the id into Settings -> Secrets and variables -> Actions -> Variables")
    print("as TELEGRAM_CHAT_ID. Then the Content Agent can message you.")


if __name__ == "__main__":
    main()
