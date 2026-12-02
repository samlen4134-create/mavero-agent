"""Ads Agent: propose which posts to boost and with what budget.

This does NOT create ads. Boosting through the API needs the Marketing API,
an ad account and a payment method, so the agent stops at a copy-paste-ready
proposal that you approve in Ads Manager.
"""

from __future__ import annotations

import datetime as dt
import sys
from zoneinfo import ZoneInfo

from . import config, memory
from .analytics import _snippet, collect
from .graph import Graph, GraphError


def main() -> None:
    cfg = config.load()
    tz = ZoneInfo(cfg["timezone"])
    ads = cfg["ads"]
    days = int(ads.get("lookback_days", 30))
    currency = ads.get("currency", "BDT")
    min_budget = int(ads.get("min_budget", 300))
    max_budget = int(ads.get("max_budget", 1500))
    user = Graph(version=cfg["graph_version"])
    now = dt.datetime.now(tz)
    iso_year, iso_week, _ = now.isocalendar()

    for page in config.pages(cfg):
        page_id = str(page["id"])
        client = Graph(user.page_token(page_id), cfg["graph_version"])
        rows = [row for row in collect(client.recent_posts(page_id, limit=50), days) if row["score"] > 0]

        if not rows:
            print(f"[{page['name']}] No posts with engagement in the last {days} days. No proposal.")
            continue

        picks = rows[:2]
        split = [0.6, 0.4] if len(picks) == 2 else [1.0]

        lines = [
            f"# Ads proposal — {page['name']} ({iso_year}-W{iso_week:02d})",
            "",
            f"Based on organic performance over the last {days} days. "
            "Nothing is spent automatically: review, then create the boost in Ads Manager.",
            "",
        ]
        for index, (row, share) in enumerate(zip(picks, split), start=1):
            budget = max(min_budget, min(max_budget, round(max_budget * share / 50) * 50))
            lines += [
                f"## {index}. {_snippet(row['message'], 80)}",
                "",
                f"- Link: {row['permalink']}",
                f"- Organic score: **{row['score']}** "
                f"({row['reactions']} reactions, {row['comments']} comments, {row['shares']} shares)",
                f"- Suggested budget: **{budget} {currency}** over 4 days",
                "- Objective: Engagement (comments + shares), then Messages if you sell in inbox",
                "- Audience: existing followers + interest targeting around "
                f"\"{page.get('niche', 'your niche')}\"; add a lookalike once you pass 1,000 followers",
                "- Stop rule: if cost per engagement is above the page average, pause on day 2",
                "",
            ]

        lines += [
            "## Checklist",
            "",
            "- [ ] Open the post, click **Boost post**",
            "- [ ] Set the budget above, duration 4 days",
            "- [ ] Check the audience is inside your delivery area",
            "- [ ] After 48h, compare cost per engagement with the other post",
            "- [ ] Log the result in `data/history.json` so next week's proposal learns from it",
            "",
        ]

        report_path = f"reports/ads-proposal-{page_id}-{iso_year}-W{iso_week:02d}.md"
        memory.write_text(report_path, "\n".join(lines))
        print(f"[{page['name']}] Proposal written: {report_path}")


if __name__ == "__main__":
    try:
        main()
    except (GraphError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
