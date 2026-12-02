"""Publish a pending post after the repo owner approves its GitHub Issue.

Triggered by .github/workflows/post-approval.yml on issue_comment.

Commands (posted as a comment on the approval issue):
    /approve              publish the post
    /edit <new caption>   replace the caption, then ask for approval again
    /reject               discard the post
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys

from . import config, memory, pending
from .graph import Graph, GraphError

ALLOWED_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}


def _event() -> dict:
    path = os.getenv("GITHUB_EVENT_PATH")
    if not path:
        raise SystemExit("[approval] GITHUB_EVENT_PATH is not set")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _is_allowed(event: dict) -> bool:
    comment = event.get("comment") or {}
    user = (comment.get("user") or {}).get("login", "")
    association = comment.get("author_association", "")
    owner = ((event.get("repository") or {}).get("owner") or {}).get("login", "")
    return user == owner or association in ALLOWED_ASSOCIATIONS


def _command(body: str) -> tuple[str, str] | None:
    match = re.match(r"^/([a-zA-Z]+)(?:\s+([\s\S]*))?$", (body or "").strip())
    if not match:
        return None
    return match.group(1).lower(), (match.group(2) or "").strip()


def _publish(cfg: dict, item: dict, user: Graph, actor: str) -> str:
    page_id = str(item["page_id"])
    client = Graph(user.page_token(page_id), cfg["graph_version"])
    message = item.get("message", "")
    image_url = (item.get("image_url") or "").strip()

    post_id = None
    if image_url:
        try:
            result = client.create_photo_post(page_id, message, image_url)
            post_id = result.get("post_id") or result.get("id")
        except GraphError as exc:
            print(f"[approval] Photo post failed ({exc}); falling back to text post.")
    if post_id is None:
        result = client.create_text_post(page_id, message)
        post_id = result.get("id")

    if not post_id:
        raise RuntimeError("Facebook did not return a post id")

    permalink = f"https://www.facebook.com/{post_id}"
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

    history = memory.load(memory.HISTORY, {"posts": []})
    history.setdefault("posts", []).append(
        {
            "page_id": page_id,
            "product_id": item.get("product_id", ""),
            "product_name": item.get("product_name", ""),
            "angle": item.get("angle", ""),
            "caption": item.get("caption", ""),
            "message": message,
            "at": now,
            "dry_run": False,
            "post_id": post_id,
            "permalink": permalink,
            "pending_id": item.get("id", ""),
            "approved_by": actor,
        }
    )
    memory.trim_history(history)
    memory.save(memory.HISTORY, history)

    item["status"] = "published"
    item["published_at"] = now
    item["post_id"] = post_id
    item["permalink"] = permalink
    item["approved_by"] = actor
    return permalink


def main() -> None:
    event = _event()
    comment = event.get("comment") or {}
    issue = event.get("issue") or {}
    body = comment.get("body") or ""
    actor = (comment.get("user") or {}).get("login", "")

    parsed = _command(body)
    if parsed is None:
        return
    command, argument = parsed

    if not _is_allowed(event):
        pending.comment_issue(
            {"issue_number": issue.get("number")},
            "Only the repository owner or a collaborator can approve posts.",
        )
        return

    queue = pending.load()
    item = None
    for candidate in queue.get("posts", []):
        if str(candidate.get("issue_number")) == str(issue.get("number")):
            item = candidate
            break

    if item is None:
        pending.comment_issue(
            {"issue_number": issue.get("number")},
            "No pending post matches this issue. It may have been cleaned up.",
        )
        return

    if command == "help":
        pending.comment_issue(
            item,
            "Commands:\n"
            "- `/approve` — publish this post\n"
            "- `/edit <new caption>` — replace the caption, then approve again\n"
            "- `/reject` — discard this post",
        )
        return

    if command not in {"approve", "edit", "reject"}:
        pending.comment_issue(
            item,
            "Unknown command. Use `/approve`, `/edit <new caption>`, or `/reject`.",
        )
        return

    if item.get("status") == "published":
        pending.comment_issue(item, f"Already published: {item.get('permalink', '')}")
        pending.close_issue(item)
        return
    if item.get("status") == "rejected":
        pending.comment_issue(item, "This post was already rejected.")
        pending.close_issue(item)
        return

    if command == "reject":
        item["status"] = "rejected"
        item["rejected_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        item["rejected_by"] = actor
        pending.save(queue)
        pending.comment_issue(item, f"Rejected by @{actor}. Nothing was posted.")
        pending.close_issue(item)
        return

    if command == "edit":
        if not argument:
            pending.comment_issue(
                item,
                "Send the full new caption like this:\n\n`/edit Your new caption text here`\n\n"
                "Existing hashtags are kept automatically.",
            )
            return

        item["caption"] = argument
        hashtags = (item.get("hashtags") or "").strip()
        if hashtags and "#" not in argument:
            item["message"] = f"{argument}\n\n{hashtags}".strip()
        else:
            item["message"] = argument
        item["edited_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        item["edited_by"] = actor
        item["edit_count"] = int(item.get("edit_count", 0)) + 1
        pending.save(queue)
        pending.update_issue(item)
        pending.comment_issue(
            item,
            f"Caption updated by @{actor}. Review it above, then reply `/approve` "
            "to publish or `/edit <new caption>` to change it again.",
        )
        return

    # command == "approve"
    cfg = config.load()
    if cfg["posting"].get("dry_run", True):
        pending.comment_issue(
            item,
            "DRY_RUN is on, so I did not publish. Set the repository variable "
            "`DRY_RUN=0` and comment `/approve` again.",
        )
        return

    user = Graph(version=cfg["graph_version"])
    try:
        permalink = _publish(cfg, item, user, actor)
    except (GraphError, RuntimeError) as exc:
        pending.comment_issue(item, f"Publish failed: `{exc}`\n\nNothing was posted. Fix the error and comment `/approve` again.")
        pending.save(queue)
        raise

    pending.save(queue)
    pending.comment_issue(item, f"Published by @{actor}: {permalink}")
    pending.close_issue(item)
    print(f"[approval] Published {item.get('id')}: {permalink}")


if __name__ == "__main__":
    try:
        main()
    except (GraphError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
