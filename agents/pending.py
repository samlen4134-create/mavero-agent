"""Pending post queue and GitHub Issue review.

Content never publishes directly when `posting.require_approval` is true.
It writes the finished post here, opens a GitHub Issue, and waits for a
`/approve`, `/edit ...` or `/reject` comment from the repo owner.
"""

from __future__ import annotations

import datetime as dt
import os
from typing import Any

import requests

from . import config, memory

PENDING = "data/pending_posts.json"


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def load() -> dict:
    return memory.load(PENDING, {"posts": []})


def save(queue: dict) -> None:
    posts = queue.get("posts", [])
    # Keep the file small: drop old rejected/published entries after 90 days.
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=90)
    kept = []
    for item in posts:
        if item.get("status") == "pending":
            kept.append(item)
            continue
        try:
            when = dt.datetime.fromisoformat(
                str(item.get("published_at") or item.get("rejected_at") or item.get("created_at")).replace("Z", "+00:00")
            )
        except (ValueError, AttributeError):
            when = None
        if when is None or when >= cutoff:
            kept.append(item)
    queue["posts"] = kept
    memory.save(PENDING, queue)


def pending_for_page(queue: dict, page_id: str) -> dict | None:
    for item in queue.get("posts", []):
        if item.get("status") == "pending" and str(item.get("page_id")) == str(page_id):
            return item
    return None


def add(
    queue: dict,
    *,
    page: dict,
    product: dict,
    caption: str,
    message: str,
    hashtags: str,
    angle: str,
) -> dict:
    item = {
        "id": f"{page['id']}-{dt.datetime.now(dt.timezone.utc):%Y%m%d%H%M%S}",
        "status": "pending",
        "page_id": str(page["id"]),
        "page_name": page["name"],
        "product_id": str(product.get("id", "")),
        "product_name": product.get("name", ""),
        "price": product.get("price", ""),
        "product_url": product.get("url", ""),
        "image_url": product.get("image_url", ""),
        "caption": caption,
        "message": message,
        "hashtags": hashtags,
        "angle": angle,
        "created_at": _now(),
        "edit_count": 0,
    }
    queue.setdefault("posts", []).append(item)
    return item


# -- GitHub Issues ---------------------------------------------------------


def _token() -> str | None:
    return config.env("GITHUB_TOKEN") or config.env("GH_TOKEN")


def github_ready() -> bool:
    return bool(_token() and config.env("GITHUB_REPOSITORY"))


def _api(method: str, path: str, **kwargs) -> requests.Response:
    token = _token()
    if not token:
        raise RuntimeError("GITHUB_TOKEN is not set")
    repo = config.env("GITHUB_REPOSITORY")
    base = config.env("GITHUB_API_URL") or "https://api.github.com"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    headers.update(kwargs.pop("headers", {}))
    resp = requests.request(
        method,
        f"{base.rstrip('/')}/repos/{repo}{path}",
        headers=headers,
        timeout=30,
        **kwargs,
    )
    if not resp.ok:
        raise RuntimeError(f"GitHub API {method} {path} failed: {resp.status_code} {resp.text[:400]}")
    return resp


def issue_body(item: dict) -> str:
    image = item.get("image_url") or ""
    image_block = f"![{item.get('product_name', 'product')}]({image})" if image else "_No image — this will be a text post._"
    link = item.get("product_url") or ""
    link_line = f"[Product page]({link})" if link else "—"
    message = (item.get("message") or "").replace("```", "'''")
    repo = config.env("GITHUB_REPOSITORY") or ""
    owner = repo.split("/", 1)[0]
    mention = f"@{owner} — " if owner else ""
    return f"""<!-- post-approval:{item.get('id')} -->
## Review this post before it goes live

{mention}new post waiting for your approval.

| | |
|---|---|
| **Page** | {item.get('page_name', '')} |
| **Product** | {item.get('product_name', '')} |
| **Price** | {item.get('price') or '—'} |
| **Product link** | {link_line} |

{image_block}

### Caption

~~~text
{message}
~~~

### What to do

Comment on this issue with one of these:

- `/approve` — publish it now
- `/edit <new caption>` — replace the caption; I will update this issue and ask for approval again
- `/reject` — discard it

_Pending ID: `{item.get('id')}`_
"""


def issue_title(item: dict) -> str:
    name = (item.get("product_name") or "Facebook post").strip()
    if len(name) > 80:
        name = name[:77].rstrip() + "..."
    price = item.get("price") or ""
    suffix = f" — {price}" if price else ""
    return f"[Approval] {item.get('page_name', '')} — {name}{suffix}"


def ensure_issue(item: dict) -> dict:
    """Create the review issue once. Safe to call repeatedly."""
    if item.get("issue_number"):
        return item
    if not github_ready():
        print("[approval] GITHUB_TOKEN/GITHUB_REPOSITORY not set; pending post saved without an issue.")
        return item

    repo = config.env("GITHUB_REPOSITORY") or ""
    owner = repo.split("/", 1)[0]
    payload = {"title": issue_title(item), "body": issue_body(item)}
    if owner:
        payload["assignees"] = [owner]

    try:
        resp = _api("POST", "/issues", json=payload)
    except RuntimeError as exc:
        if not owner:
            raise
        print(f"[approval] Could not assign the issue to @{owner}; creating it without an assignee. {exc}")
        payload.pop("assignees", None)
        resp = _api("POST", "/issues", json=payload)

    data = resp.json()
    item["issue_number"] = data.get("number")
    item["issue_url"] = data.get("html_url", "")
    item["issue_created_at"] = _now()
    print(f"[approval] Review issue #{item['issue_number']}: {item['issue_url']}")
    return item


def update_issue(item: dict) -> None:
    number = item.get("issue_number")
    if not number or not github_ready():
        return
    _api("PATCH", f"/issues/{number}", json={"body": issue_body(item)})


def comment_issue(item: dict, text: str) -> None:
    number = item.get("issue_number")
    if not number or not github_ready():
        return
    _api("POST", f"/issues/{number}/comments", json={"body": text})


def close_issue(item: dict) -> None:
    number = item.get("issue_number")
    if not number or not github_ready():
        return
    _api("PATCH", f"/issues/{number}", json={"state": "closed"})


# -- optional notifications ------------------------------------------------


def _discover_telegram_chat(token: str) -> str | None:
    """Fall back to the first chat that has messaged the bot.

    This lets the setup work with only TELEGRAM_BOT_TOKEN: the user opens the
    bot, taps Start, and the next Content Agent run finds the chat itself.
    """
    try:
        resp = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20)
        payload = resp.json()
    except (requests.RequestException, ValueError):
        return None
    if not payload.get("ok"):
        return None
    for update in payload.get("result", []):
        message = (
            update.get("message")
            or update.get("edited_message")
            or update.get("channel_post")
            or {}
        )
        chat = message.get("chat") or {}
        if chat.get("id") is not None:
            return str(chat["id"])
    return None


def _notify_telegram(text: str) -> None:
    token = config.env("TELEGRAM_BOT_TOKEN")
    if not token:
        return
    chat_id = config.env("TELEGRAM_CHAT_ID") or _discover_telegram_chat(token)
    if not chat_id:
        print(
            "[approval] Telegram token set but no chat found. "
            "Open the bot in Telegram, tap Start, then run again."
        )
        return
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": text,
                "disable_web_page_preview": False,
            },
            timeout=20,
        )
        if resp.ok:
            print("[approval] Telegram notification sent.")
        else:
            print(f"[approval] Telegram notification failed: {resp.status_code} {resp.text[:200]}")
    except requests.RequestException as exc:
        print(f"[approval] Telegram notification failed: {exc}")


def _notify_callmebot(text: str) -> None:
    # CallMeBot's free WhatsApp bot is often full and hides its number, so this
    # is kept only as a best-effort fallback. Telegram is the reliable channel.
    phone = config.env("WHATSAPP_PHONE")
    api_key = config.env("CALLMEBOT_API_KEY")
    if not (phone and api_key):
        return
    try:
        resp = requests.get(
            "https://api.callmebot.com/whatsapp.php",
            params={"phone": phone, "text": text, "apikey": api_key},
            timeout=20,
        )
        if resp.ok:
            print("[approval] WhatsApp notification sent.")
        else:
            print(f"[approval] WhatsApp notification failed: {resp.status_code} {resp.text[:200]}")
    except requests.RequestException as exc:
        print(f"[approval] WhatsApp notification failed: {exc}")


def _notify_webhook(text: str, url: str, item: dict) -> None:
    webhook = config.env("NOTIFY_WEBHOOK_URL")
    if not webhook:
        return
    try:
        resp = requests.post(
            webhook,
            json={"text": text, "issue_url": url, "pending_id": item.get("id")},
            timeout=20,
        )
        if not resp.ok:
            print(f"[approval] Webhook notification failed: {resp.status_code} {resp.text[:200]}")
    except requests.RequestException as exc:
        print(f"[approval] Webhook notification failed: {exc}")


def notify(item: dict) -> None:
    """Send the review link to Telegram, CallMeBot, or any generic webhook.

    All are optional and best-effort. The GitHub Issue is the actual approval
    surface; these channels only tell you that a post is waiting.
    """
    url = item.get("issue_url") or ""
    if not url:
        return
    text = (
        f"{item.get('page_name', 'Facebook Page')}: new post needs approval\n"
        f"{item.get('product_name', '')} — {item.get('price', '')}\n"
        f"Review: {url}\n"
        f"Approve with /approve in the issue."
    )

    _notify_telegram(text)
    _notify_callmebot(text)
    _notify_webhook(text, url, item)


def as_dict(item: dict) -> dict[str, Any]:
    """Small helper for callers that want a copy instead of the live dict."""
    return dict(item)
