"""Analytics Agent: weekly report on which posts performed best."""

from __future__ import annotations

import datetime as dt
import sys
from zoneinfo import ZoneInfo

from . import brain, config, memory
from .brain import BrainError
from .graph import Graph, GraphError
from .metrics import counts, score


def _parse(ts: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def _snippet(text: str, size: int = 60) -> str:
    text = " ".join((text or "").split()).replace("|", "/")
    return (text[: size - 1] + "…") if len(text) > size else (text or "(no text)")


def collect(posts: list[dict], days: int) -> list[dict]:
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    rows = []
    for post in posts:
        created = _parse(post.get("created_time", ""))
        if created is None or created < cutoff:
            continue
        c = counts(post)
        rows.append(
            {
                "id": post.get("id"),
                "message": post.get("message", ""),
                "created": created,
                "permalink": post.get("permalink_url", ""),
                "score": score(post),
                **c,
            }
        )
    rows.sort(key=lambda row: row["score"], reverse=True)
    return rows


def ai_insights(cfg: dict, page: dict, rows: list[dict]) -> list[str]:
    if not rows:
        return []
    lines = [
        f"- score={r['score']} reactions={r['reactions']} comments={r['comments']} "
        f"shares={r['shares']} :: {_snippet(r['message'], 90)}"
        for r in rows[:10]
    ]
    prompt = f"""You are a social media analyst for the Facebook page "{page['name']}" ({page.get('niche', '')}).
Last {cfg['analytics'].get('lookback_days', 7)} days, best to worst:
{chr(10).join(lines)}

Write 3 short bullet insights for the owner in English.
Each bullet: one observation about what worked (or failed) + one concrete action for next week.
No fluff, no intro, max 35 words per bullet. Start each line with "- "."""
    try:
        return [line.strip() for line in brain.text(prompt, cfg).splitlines() if line.strip().startswith("-")]
    except BrainError as exc:
        print(f"[analytics] AI insight skipped: {exc}")
        return []


def main() -> None:
    cfg = config.load()
    tz = ZoneInfo(cfg["timezone"])
    days = int(cfg["analytics"].get("lookback_days", 7))
    top_n = int(cfg["analytics"].get("top_n", 3))
    user = Graph(version=cfg["graph_version"])
    now = dt.datetime.now(tz)
    iso_year, iso_week, _ = now.isocalendar()

    for page in config.pages(cfg):
        page_id = str(page["id"])
        client = Graph(user.page_token(page_id), cfg["graph_version"])
        rows = collect(client.recent_posts(page_id, limit=50), days)

        totals = {key: sum(r[key] for r in rows) for key in ("reactions", "comments", "shares", "score")}
        start = now - dt.timedelta(days=days)

        lines = [
            f"# Weekly analytics — {page['name']} ({iso_year}-W{iso_week:02d})",
            "",
            f"Window: {start:%Y-%m-%d} → {now:%Y-%m-%d} ({cfg['timezone']})",
            "",
            f"**Totals:** {len(rows)} posts · {totals['reactions']} reactions · "
            f"{totals['comments']} comments · {totals['shares']} shares · "
            f"engagement score {totals['score']}",
            "",
            "| # | Post | Date | Reactions | Comments | Shares | Score |",
            "|---|---|---|---|---|---|---|",
        ]
        for index, row in enumerate(rows, start=1):
            link = f"[{_snippet(row['message'])}]({row['permalink']})" if row["permalink"] else _snippet(row["message"])
            lines.append(
                f"| {index} | {link} | {row['created'].astimezone(tz):%Y-%m-%d} | "
                f"{row['reactions']} | {row['comments']} | {row['shares']} | {row['score']} |"
            )

        if rows:
            best = rows[0]
            lines += [
                "",
                "## Best post",
                f"[{_snippet(best['message'], 120)}]({best['permalink']})",
                "",
                f"Score **{best['score']}** · {best['comments']} comments · {best['shares']} shares.",
            ]

        lines += ["", f"## Top {top_n} to reuse as a template", ""]
        for row in rows[:top_n]:
            lines.append(f"- {_snippet(row['message'], 80)} (score {row['score']})")

        insights = ai_insights(cfg, page, rows)
        lines += ["", "## What to do next week", ""]
        lines += insights or ["- Not enough data yet, or AI insight unavailable. Keep posting daily."]
        lines.append("")

        report_path = f"reports/analytics-{page_id}-{iso_year}-W{iso_week:02d}.md"
        memory.write_text(report_path, "\n".join(lines))
        print(f"[{page['name']}] Report written: {report_path}")
        print(f"[{page['name']}] {len(rows)} posts, score {totals['score']}, best {rows[0]['score'] if rows else 0}")


if __name__ == "__main__":
    try:
        main()
    except (GraphError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
