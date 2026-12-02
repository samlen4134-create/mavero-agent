"""Engagement metrics that always exist on the post object.

We deliberately avoid Page Insights for scoring: insight metric names change
between Graph API versions, while reactions/comments/shares are stable.
"""

from __future__ import annotations


def _summary_count(obj: dict, key: str) -> int:
    node = obj.get(key) or {}
    return int((node.get("summary") or {}).get("total_count") or 0)


def counts(post: dict) -> dict:
    return {
        "reactions": _summary_count(post, "reactions"),
        "comments": _summary_count(post, "comments"),
        "shares": int((post.get("shares") or {}).get("count") or 0),
    }


def score(post: dict) -> int:
    """Weighted engagement. Comments and shares matter more than likes."""
    c = counts(post)
    return c["reactions"] + c["comments"] * 3 + c["shares"] * 5
