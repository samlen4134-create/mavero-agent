"""Publish a reply draft from data/outbox.json.

Usage:
    python -m agents.approve                 # list pending drafts
    python -m agents.approve <comment_id>    # publish one
    python -m agents.approve ALL             # publish every pending draft
"""

from __future__ import annotations

import datetime as dt
import sys

from . import config, memory
from .graph import Graph, GraphError


def main() -> None:
    cfg = config.load()
    outbox = memory.load(memory.OUTBOX, {"pending": []})
    replied = memory.load(memory.REPLIED, {"comments": {}})
    pending = outbox.get("pending", [])

    if not pending:
        print("Outbox is empty. Nothing to approve.")
        return

    target = sys.argv[1] if len(sys.argv) > 1 else None
    if not target:
        for item in pending:
            print(f"{item['comment_id']}  [{item.get('category', '?')}]  {item.get('permalink', '')}")
            print(f"  comment: {item.get('comment', '')[:120]}")
            print(f"  reply:   {item.get('reply', '')}")
            print()
        print("Publish one:  python -m agents.approve <comment_id>")
        print("Publish all:  python -m agents.approve ALL")
        return

    if target == "ALL":
        selected = pending
    else:
        selected = [item for item in pending if item.get("comment_id") == target]

    if not selected:
        raise SystemExit(f"No pending draft for comment id {target}")

    user = Graph(version=cfg["graph_version"])
    clients: dict[str, Graph] = {}
    published = []

    for item in selected:
        page_id = str(item.get("page_id") or "")
        if not page_id:
            print(f"SKIP {item['comment_id']}: missing page_id, re-run the reply agent first.")
            continue
        if page_id not in clients:
            clients[page_id] = Graph(user.page_token(page_id), cfg["graph_version"])
        clients[page_id].reply_to_comment(item["comment_id"], item["reply"])
        replied.setdefault("comments", {})[item["comment_id"]] = {
            "status": "replied",
            "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "category": item.get("category", "other"),
            "approved": True,
        }
        published.append(item["comment_id"])
        print(f"Published reply to {item['comment_id']}")

    published_set = set(published)
    outbox["pending"] = [p for p in pending if p.get("comment_id") not in published_set]
    memory.save(memory.OUTBOX, outbox)
    memory.save(memory.REPLIED, replied)
    print(f"Done. Published {len(published)} reply of {len(selected)} selected.")


if __name__ == "__main__":
    try:
        main()
    except (GraphError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
