"""Reply Agent: read new comments, draft or publish replies.

By default (auto_reply: false) replies are written to data/outbox.json for a
human to approve. Nothing is posted publicly without you turning that on.
"""

from __future__ import annotations

import datetime as dt
import sys
from zoneinfo import ZoneInfo

from . import brain, config, memory
from .brain import BrainError
from .graph import Graph, GraphError


def _parse(ts: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def _handled_today(replied: dict, tz: ZoneInfo) -> int:
    today = dt.datetime.now(tz).date()
    count = 0
    for entry in replied.get("comments", {}).values():
        at = _parse(entry.get("at", ""))
        if at and at.astimezone(tz).date() == today:
            count += 1
    return count


def collect_candidates(
    client: Graph,
    page: dict,
    posts: list[dict],
    replied: dict,
    cfg: dict,
    now: dt.datetime,
) -> list[dict]:
    reply_cfg = cfg["reply"]
    skip_words = [w.lower() for w in reply_cfg.get("skip_words", [])]
    oldest = now - dt.timedelta(days=int(reply_cfg.get("lookback_days", 14)))
    page_id = str(page["id"])

    found = []
    for post in posts:
        created = _parse(post.get("created_time", ""))
        if created and created < oldest:
            continue
        for comment in client.comments(post["id"]):
            cid = comment.get("id")
            text = (comment.get("message") or "").strip()
            if not cid or cid in replied.get("comments", {}):
                continue
            if comment.get("parent"):  # it is a reply, not a top-level comment
                continue
            if (comment.get("comments") or {}).get("data"):  # already answered
                continue
            author_id = str((comment.get("from") or {}).get("id", ""))
            if author_id == page_id:
                continue
            if len(text) < 2 or any(word in text.lower() for word in skip_words):
                continue
            found.append(
                {
                    "comment_id": cid,
                    "post_id": post["id"],
                    "post": (post.get("message") or "")[:200],
                    "comment": text[:400],
                    "created_time": comment.get("created_time", ""),
                    "permalink": comment.get("permalink_url")
                    or post.get("permalink_url", ""),
                }
            )

    found.sort(key=lambda item: item.get("created_time", ""))
    return found


def build_prompt(cfg: dict, page: dict, candidates: list[dict]) -> str:
    brand = cfg.get("brand", {})
    voice = page.get("voice") or brand.get("voice", "friendly")
    payload = [
        {"comment_id": c["comment_id"], "post": c["post"], "comment": c["comment"]}
        for c in candidates
    ]
    return f"""You are the social media manager replying publicly to comments on the Facebook page "{page['name']}".
Niche: {page.get('niche', 'small business')}
Brand voice: {voice}

For each comment below, choose a category and write one short public reply.
Categories: question, praise, complaint, spam, other.

RULES
- Reply in the same language as the comment (English, Bangla, or mixed).
- 1-3 short sentences. Sound like a human, not a bot.
- Never promise refunds, discounts, delivery dates, or health/legal outcomes.
- Never argue. For a complaint you cannot fix publicly, apologise briefly and ask them to message the page.
- Spam, scams or abuse: category "spam" and reply "".
- No hashtags, no links, at most one emoji.
- Never say you are an AI or a bot.

Comments (JSON array):
{payload}

Return JSON exactly:
{{"replies": [{{"comment_id": "...", "category": "question", "reply": "..."}}]}}"""


def run_page(
    cfg: dict,
    user: Graph,
    page: dict,
    replied: dict,
    outbox: dict,
    tz: ZoneInfo,
    budget: int,
) -> int:
    if budget <= 0:
        print(f"[{page['name']}] SKIP: daily reply cap reached.")
        return 0

    page_id = str(page["id"])
    client = Graph(user.page_token(page_id), cfg["graph_version"])
    posts = client.recent_posts(page_id, limit=8)
    candidates = collect_candidates(
        client, page, posts, replied, cfg, dt.datetime.now(dt.timezone.utc)
    )
    if not candidates:
        print(f"[{page['name']}] No new comments.")
        return 0

    per_run = int(cfg["reply"].get("max_per_run", 5))
    candidates = candidates[: min(per_run, budget)]
    print(f"[{page['name']}] {len(candidates)} comment(s) to handle.")

    result = brain.json_object(build_prompt(cfg, page, candidates), cfg)
    answers = {
        str(item.get("comment_id")): item
        for item in result.get("replies", [])
        if isinstance(item, dict) and item.get("comment_id")
    }

    auto_reply = bool(cfg["reply"].get("auto_reply", False))
    max_chars = int(cfg["reply"].get("max_reply_chars", 400))
    handled = 0

    for candidate in candidates:
        cid = candidate["comment_id"]
        answer = answers.get(cid)
        now_iso = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

        if not answer:
            replied["comments"][cid] = {"status": "no_answer", "at": now_iso}
            print(f"  - {cid}: no answer from AI, skipped")
            continue

        category = str(answer.get("category", "other")).lower()
        text = (answer.get("reply") or "").strip()[:max_chars]

        if category == "spam" or not text:
            replied["comments"][cid] = {"status": "skipped", "at": now_iso, "category": category}
            print(f"  - {cid}: {category}, no reply")
            continue

        if auto_reply:
            client.reply_to_comment(cid, text)
            replied["comments"][cid] = {"status": "replied", "at": now_iso, "category": category}
            print(f"  + {cid}: replied ({category})")
        else:
            pending = [p for p in outbox.get("pending", []) if p.get("comment_id") != cid]
            pending.append(
                {
                    "comment_id": cid,
                    "post_id": candidate["post_id"],
                    "page_id": page_id,
                    "permalink": candidate["permalink"],
                    "comment": candidate["comment"],
                    "reply": text,
                    "category": category,
                    "page": page["name"],
                    "created_at": now_iso,
                }
            )
            outbox["pending"] = pending
            replied["comments"][cid] = {"status": "drafted", "at": now_iso, "category": category}
            print(f"  > {cid}: draft saved ({category}) -> {text[:80]}")

        handled += 1

    return handled


def main() -> None:
    cfg = config.load()
    if not cfg["reply"].get("enabled", True):
        print("Reply agent is disabled in config.yaml")
        return

    tz = ZoneInfo(cfg["timezone"])
    replied = memory.load(memory.REPLIED, {"comments": {}})
    outbox = memory.load(memory.OUTBOX, {"pending": []})
    user = Graph(version=cfg["graph_version"])

    daily_cap = int(cfg["reply"].get("max_per_day", 10))
    budget = max(0, daily_cap - _handled_today(replied, tz))

    handled = 0
    for page in config.pages(cfg):
        handled += run_page(cfg, user, page, replied, outbox, tz, budget - handled)

    memory.save(memory.REPLIED, replied)
    memory.save(memory.OUTBOX, outbox)
    print(f"Done. Handled {handled} comment(s).")


if __name__ == "__main__":
    try:
        main()
    except (GraphError, BrainError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
