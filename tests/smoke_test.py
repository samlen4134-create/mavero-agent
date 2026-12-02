"""Offline smoke test. No network calls, no real tokens.

Run:  python -m tests.smoke_test
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

REAL_ROOT = Path(__file__).resolve().parent.parent


CONFIG = {
    "timezone": "Asia/Dhaka",
    "graph_version": "v27.0",
    "ai": {"model": "gemini-3.5-flash-lite", "language": "en", "temperature": 0.8, "max_output_tokens": 512},
    "posting": {"dry_run": True, "require_approval": True, "posts_per_day": 1, "min_hours_between_posts": 20},
    "reply": {
        "enabled": True,
        "auto_reply": False,
        "lookback_days": 14,
        "max_per_run": 5,
        "max_per_day": 10,
        "max_reply_chars": 400,
        "skip_words": ["scam"],
    },
    "analytics": {"lookback_days": 7, "top_n": 3},
    "ads": {"currency": "BDT", "min_budget": 300, "max_budget": 1500, "lookback_days": 30},
    "brand": {"voice": "friendly", "banned_claims": []},
    "pages": [
        {
            "id": "123456789012345",
            "name": "Test Page",
            "language": "en",
            "niche": "testing",
            "products_file": "data/products.json",
        }
    ],
}


def _setup_workspace(tmp: str) -> Path:
    root = Path(tmp)
    (root / "data").mkdir(parents=True)
    (root / "config.yaml").write_text(yaml.safe_dump(CONFIG), encoding="utf-8")
    (root / "data" / "products.json").write_text(
        json.dumps(
            {
                "products": [
                    {"id": "p1", "name": "Ring", "price": "100 BDT", "description": "silver"},
                    {"id": "p2", "name": "Pendant", "price": "200 BDT", "description": "brass"},
                ]
            }
        ),
        encoding="utf-8",
    )
    (root / "data" / "history.json").write_text('{"posts": []}', encoding="utf-8")
    return root


def main() -> None:
    from agents import analytics, brain, config, content, memory, metrics, pending, reply

    os.environ["FB_USER_TOKEN"] = "dummy-token"
    os.environ["GEMINI_API_KEY"] = "dummy-key"
    os.environ["DRY_RUN"] = "1"
    os.environ.pop("FB_PAGE_ID", None)
    os.environ.pop("FORCE", None)

    tmp = tempfile.mkdtemp(prefix="page-agent-test-")
    try:
        root = _setup_workspace(tmp)
        config.ROOT = root

        # --- metrics -----------------------------------------------------
        post = {
            "reactions": {"summary": {"total_count": 10}},
            "comments": {"summary": {"total_count": 2}},
            "shares": {"count": 1},
        }
        assert metrics.counts(post) == {"reactions": 10, "comments": 2, "shares": 1}
        assert metrics.score(post) == 10 + 2 * 3 + 1 * 5

        # --- content agent, dry run -------------------------------------
        cfg = config.load()
        assert cfg["posting"]["dry_run"] is True

        calls = []

        def fake_json(prompt, cfg_):
            calls.append(prompt)
            assert "Ring" in prompt or "Pendant" in prompt
            return {"caption": "A caption about the product.", "angle": "craft", "hashtags": ["#handmade"]}

        content.brain.json_object = fake_json
        content.main()
        content.main()  # dry runs must be repeatable for iteration

        history = json.loads((root / "data" / "history.json").read_text(encoding="utf-8"))
        assert len(history["posts"]) == 2, history
        assert all(entry["dry_run"] for entry in history["posts"])
        assert history["posts"][0]["product_id"] != history["posts"][1]["product_id"], "should rotate products"
        assert "#handmade" in history["posts"][0]["message"]
        assert len(list((root / "data" / "drafts").glob("*.json"))) == 1

        # --- pending approval queue -------------------------------------
        queue = {"posts": []}
        page_cfg = config.pages(cfg)[0]
        item = pending.add(
            queue,
            page=page_cfg,
            product={"id": "p1", "name": "Ring", "price": "100 BDT", "url": "", "image_url": ""},
            caption="Draft caption",
            message="Draft caption\n\n#handmade",
            hashtags="#handmade",
            angle="craft",
        )
        assert pending.pending_for_page(queue, page_cfg["id"]) is item
        assert "/approve" in pending.issue_body(item)
        pending.save(queue)
        assert json.loads((root / "data" / "pending_posts.json").read_text(encoding="utf-8"))["posts"][0]["id"] == item["id"]

        # --- approval notifications (Telegram) --------------------------
        sent = []

        class FakeResponse:
            ok = True
            status_code = 200
            text = ""

        class FakeRequests:
            RequestException = Exception

            @staticmethod
            def post(url, **kwargs):
                sent.append((url, kwargs))
                return FakeResponse()

            @staticmethod
            def get(url, **kwargs):
                sent.append((url, kwargs))
                return FakeResponse()

        real_requests = pending.requests
        pending.requests = FakeRequests
        os.environ["TELEGRAM_BOT_TOKEN"] = "123:abc"
        os.environ["TELEGRAM_CHAT_ID"] = "42"
        os.environ.pop("WHATSAPP_PHONE", None)
        os.environ.pop("CALLMEBOT_API_KEY", None)
        os.environ.pop("NOTIFY_WEBHOOK_URL", None)
        item["issue_url"] = "https://github.com/o/r/issues/1"
        pending.notify(item)
        pending.requests = real_requests
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        os.environ.pop("TELEGRAM_CHAT_ID", None)
        telegram = [kw for url, kw in sent if "api.telegram.org" in url]
        assert telegram, sent
        assert "bot123:abc/sendMessage" in sent[0][0]
        assert telegram[0]["json"]["chat_id"] == "42"
        assert "issues/1" in telegram[0]["json"]["text"]

        # real posts today must block a second post
        history["posts"][0]["dry_run"] = False
        assert content.already_posted_today(history, "123456789012345", ZoneInfo("Asia/Dhaka"))

        # --- reply filtering --------------------------------------------
        now = dt.datetime.now(dt.timezone.utc)
        posts = [{"id": "p1", "created_time": (now - dt.timedelta(hours=1)).isoformat(), "permalink_url": ""}]
        comments = [
            {"id": "c1", "message": "Is this available in blue?", "from": {"id": "u1"}, "created_time": now.isoformat()},
            {"id": "c2", "message": "total scam", "from": {"id": "u2"}, "created_time": now.isoformat()},
            {"id": "c3", "message": "nice", "from": {"id": "123456789012345"}, "created_time": now.isoformat()},
            {"id": "c4", "message": "reply to me", "from": {"id": "u4"}, "parent": {"id": "c1"}, "created_time": now.isoformat()},
        ]

        class FakeGraph:
            def comments(self, post_id):
                return comments

        page = config.pages(cfg)[0]
        found = reply.collect_candidates(FakeGraph(), page, posts, {"comments": {"c9": {}}}, cfg, now)
        assert [c["comment_id"] for c in found] == ["c1"], found

        # --- analytics ---------------------------------------------------
        rows = analytics.collect(
            [
                {"id": "a", "message": "low", "created_time": (now - dt.timedelta(days=1)).isoformat(),
                 "reactions": {"summary": {"total_count": 1}}, "comments": {"summary": {"total_count": 0}}},
                {"id": "b", "message": "high", "created_time": (now - dt.timedelta(days=1)).isoformat(),
                 "reactions": {"summary": {"total_count": 1}}, "comments": {"summary": {"total_count": 5}},
                 "shares": {"count": 2}},
            ],
            7,
        )
        assert [r["id"] for r in rows] == ["b", "a"], rows

        # --- repo files --------------------------------------------------
        for name in ("content", "reply", "weekly", "token-check", "approve", "import", "post-approval", "telegram-chat-id"):
            yaml.safe_load((REAL_ROOT / ".github" / "workflows" / f"{name}.yml").read_text(encoding="utf-8"))
        for module in ("content", "reply", "analytics", "ads", "token_check", "approve", "pending", "post_approval", "import_products", "telegram_chat_id"):
            __import__(f"agents.{module}")

        print("SMOKE TEST PASSED")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
