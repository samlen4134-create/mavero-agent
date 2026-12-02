"""Content Agent: pick a product, write one post with Gemini, publish it."""

from __future__ import annotations

import datetime as dt
import sys
from zoneinfo import ZoneInfo

from . import brain, config, memory, pending
from .graph import Graph, GraphError


def _parse(ts: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def already_posted_today(history: dict, page_id: str, tz: ZoneInfo) -> bool:
    today = dt.datetime.now(tz).date()
    for entry in history.get("posts", []):
        if entry.get("page_id") != page_id or entry.get("dry_run"):
            continue
        posted_at = _parse(entry.get("at", ""))
        if posted_at and posted_at.astimezone(tz).date() == today:
            return True
    return False


def hours_since_last_post(history: dict, page_id: str) -> float | None:
    latest = None
    for entry in history.get("posts", []):
        if entry.get("page_id") != page_id or entry.get("dry_run"):
            continue
        posted_at = _parse(entry.get("at", ""))
        if posted_at and (latest is None or posted_at > latest):
            latest = posted_at
    if latest is None:
        return None
    return (dt.datetime.now(dt.timezone.utc) - latest).total_seconds() / 3600


def pick_product(products: list[dict], history: dict, page_id: str) -> dict:
    stats = {p["id"]: {"count": 0, "last": ""} for p in products}
    for entry in history.get("posts", []):
        if entry.get("page_id") != page_id:
            continue
        pid = entry.get("product_id")
        if pid in stats:
            stats[pid]["count"] += 1
            stats[pid]["last"] = max(stats[pid]["last"], entry.get("at", ""))
    # Never-posted first, then least recently used.
    return min(products, key=lambda p: (stats[p["id"]]["last"], stats[p["id"]]["count"]))


def build_prompt(cfg: dict, page: dict, product: dict, recent_angles: list[str]) -> str:
    brand = cfg.get("brand", {})
    language = page.get("language") or cfg["ai"]["language"]
    voice = page.get("voice") or brand.get("voice", "friendly")
    banned = ", ".join(brand.get("banned_claims", [])) or "none"
    previous = "\n".join(f"- {a}" for a in recent_angles[-5:]) or "- (none yet)"

    return f"""You are the social media writer for "{page['name']}", a {page.get('niche', 'small business')}.
Write ONE Facebook post in {language}.

PRODUCT DATA (use only these facts, never invent anything):
name: {product.get('name')}
price: {product.get('price')}
description: {product.get('description')}
offer: {product.get('offer') or 'none'}
link: {product.get('url') or 'none'}

BRAND VOICE: {voice}
NEVER use these claims or phrases: {banned}
AVOID repeating these recent angles:
{previous}

RULES
- Hook in the first line; Facebook truncates around 125 characters.
- 60-120 words for the body, then one clear call to action.
- At most 3 emojis. No ALL CAPS. No clickbait.
- If price or link is missing in the data, do not mention it.
- Do not put hashtags inside the caption. Return them separately.

Return JSON exactly in this shape:
{{"caption": "...", "angle": "short label for this angle", "hashtags": ["#tag", "#tag"]}}"""


def run_page(cfg: dict, user: Graph, page: dict, history: dict, tz: ZoneInfo) -> bool:
    page_id = str(page["id"])
    posting = cfg["posting"]
    require_approval = bool(posting.get("require_approval", True))
    queue = pending.load()

    if require_approval:
        waiting = pending.pending_for_page(queue, page_id)
        if waiting:
            try:
                if not waiting.get("issue_number"):
                    pending.ensure_issue(waiting)
                    pending.save(queue)
            except RuntimeError as exc:
                print(f"[{page['name']}] Pending post exists but its review issue failed: {exc}")
            print(
                f"[{page['name']}] SKIP: waiting for approval on "
                f"issue #{waiting.get('issue_number', '?')} ({waiting.get('product_name', '')})."
            )
            return False

    if config.env("FORCE") != "1":
        if already_posted_today(history, page_id, tz):
            print(f"[{page['name']}] SKIP: already posted today.")
            return False
        gap = hours_since_last_post(history, page_id)
        minimum = float(posting.get("min_hours_between_posts", 20))
        if gap is not None and gap < minimum:
            print(f"[{page['name']}] SKIP: last post was {gap:.1f}h ago (min {minimum}h).")
            return False

    products = memory.load(page.get("products_file", "data/products.json")).get("products", [])
    if not products:
        print(f"[{page['name']}] SKIP: no products in {page.get('products_file')}.")
        return False

    product = pick_product(products, history, page_id)
    recent_angles = [
        e.get("angle", "")
        for e in history.get("posts", [])
        if e.get("page_id") == page_id and e.get("angle")
    ]

    print(f"[{page['name']}] Product: {product['name']} ({product['id']})")
    generated = brain.json_object(build_prompt(cfg, page, product, recent_angles), cfg)

    caption = (generated.get("caption") or "").strip()
    if not caption:
        raise RuntimeError("Gemini returned an empty caption")
    hashtags = " ".join(t for t in generated.get("hashtags", []) if t.startswith("#"))
    message = f"{caption}\n\n{hashtags}".strip()

    entry = {
        "page_id": page_id,
        "product_id": product["id"],
        "product_name": product.get("name", ""),
        "angle": generated.get("angle", ""),
        "caption": caption,
        "message": message,
        "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "dry_run": bool(posting.get("dry_run", True)),
    }

    if entry["dry_run"]:
        print(f"[{page['name']}] DRY RUN - not publishing. Draft:\n{'-' * 60}\n{message}\n{'-' * 60}")
        memory.save(f"data/drafts/{page_id}-{dt.datetime.now(tz):%Y-%m-%d}.json", entry)
        history.setdefault("posts", []).append(entry)
        memory.trim_history(history)
        memory.save(memory.HISTORY, history)
    elif require_approval:
        item = pending.add(
            queue,
            page=page,
            product=product,
            caption=caption,
            message=message,
            hashtags=hashtags,
            angle=generated.get("angle", ""),
        )
        pending.save(queue)
        try:
            pending.ensure_issue(item)
            pending.save(queue)
            pending.notify(item)
        except RuntimeError as exc:
            pending.save(queue)
            raise RuntimeError(
                f"Post saved as pending, but the review issue could not be created: {exc}"
            ) from exc
        print(
            f"[{page['name']}] APPROVAL REQUIRED - not publishing.\n"
            f"{'-' * 60}\n{message}\n{'-' * 60}\n"
            f"Review issue: {item.get('issue_url') or '(issue missing)'}"
        )
    else:
        page_client = Graph(user.page_token(page_id), cfg["graph_version"])
        image_url = (product.get("image_url") or "").strip()
        post_id = None
        if image_url:
            try:
                result = page_client.create_photo_post(page_id, message, image_url)
                post_id = result.get("post_id") or result.get("id")
            except GraphError as exc:
                # A broken/blocked image URL should not cost the whole day's post.
                print(f"[{page['name']}] Photo post failed ({exc}); falling back to text post.")
        if post_id is None:
            result = page_client.create_text_post(page_id, message)
            post_id = result.get("id")
        entry["post_id"] = post_id
        entry["permalink"] = f"https://www.facebook.com/{post_id}" if post_id else ""
        print(f"[{page['name']}] Published: {entry['permalink']}")

        history.setdefault("posts", []).append(entry)
        memory.trim_history(history)
        memory.save(memory.HISTORY, history)
    return True


def main() -> None:
    cfg = config.load()
    tz = ZoneInfo(cfg["timezone"])
    history = memory.load(memory.HISTORY, {"posts": []})
    user = Graph(version=cfg["graph_version"])

    posted = False
    for page in config.pages(cfg):
        posted = run_page(cfg, user, page, history, tz) or posted

    if posted and cfg["posting"].get("dry_run", True):
        print("\nDry run finished. Set repo variable DRY_RUN=0 to publish for real.")
    elif posted and cfg["posting"].get("require_approval", True):
        print("\nPost is waiting for approval. Open the GitHub issue and comment /approve or /edit <caption>.")


if __name__ == "__main__":
    try:
        main()
    except (GraphError, brain.BrainError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
