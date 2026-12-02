"""Minimal Facebook Graph API client."""

from __future__ import annotations

import time

import requests

from . import config

# Error codes Facebook uses for throttling / temporary problems.
TRANSIENT_CODES = {1, 2, 4, 17, 32, 341, 613}


class GraphError(RuntimeError):
    pass


class Graph:
    def __init__(self, token: str | None = None, version: str | None = None):
        self.token = token or config.env("FB_USER_TOKEN") or ""
        if not self.token:
            raise GraphError("FB_USER_TOKEN is not set")
        self.version = version or config.env("GRAPH_VERSION") or "v23.0"
        self.base = f"https://graph.facebook.com/{self.version}"
        self.session = requests.Session()
        self._page_tokens: dict[str, str] = {}

    # -- low level -------------------------------------------------------
    def _request(self, method: str, path: str, **params):
        params = {k: v for k, v in params.items() if v is not None}
        params.setdefault("access_token", self.token)
        url = f"{self.base}/{path.lstrip('/')}"

        last_error = None
        for attempt in range(4):
            try:
                resp = self.session.request(method, url, params=params, timeout=45)
            except requests.RequestException as exc:
                last_error = {"message": str(exc)}
                time.sleep(min(30, 3 * 2**attempt))
                continue

            if resp.ok:
                return resp.json()

            try:
                error = resp.json().get("error", {})
            except ValueError:
                error = {}
            last_error = error or {"message": resp.text[:300], "code": resp.status_code}

            if error.get("code") in TRANSIENT_CODES or resp.status_code >= 500:
                time.sleep(min(30, 3 * 2**attempt))
                continue
            break

        raise GraphError(f"{method} {path} failed: {last_error}")

    def get(self, path: str, **params):
        return self._request("GET", path, **params)

    def post(self, path: str, **params):
        return self._request("POST", path, **params)

    # -- identity --------------------------------------------------------
    def me(self) -> dict:
        return self.get("me", fields="id,name")

    def page_token(self, page_id: str) -> str:
        """Exchange the user token for a page token (cached per process)."""
        page_id = str(page_id)
        if page_id not in self._page_tokens:
            data = self.get(page_id, fields="name,access_token")
            token = data.get("access_token")
            if not token:
                raise GraphError(
                    f"No access_token returned for page {page_id}. "
                    "Check that you are an admin of the page and that the token has "
                    "pages_show_list + pages_manage_posts."
                )
            self._page_tokens[page_id] = token
        return self._page_tokens[page_id]

    # -- publishing ------------------------------------------------------
    def create_text_post(self, page_id: str, message: str) -> dict:
        return self.post(f"{page_id}/feed", message=message)

    def create_photo_post(self, page_id: str, message: str, image_url: str) -> dict:
        return self.post(
            f"{page_id}/photos", url=image_url, caption=message, published="true"
        )

    def recent_posts(self, page_id: str, limit: int = 10) -> list[dict]:
        data = self.get(
            f"{page_id}/posts",
            fields=(
                "id,message,created_time,permalink_url,shares,"
                "reactions.summary(true).limit(0),comments.summary(true).limit(0)"
            ),
            limit=limit,
        )
        return data.get("data", [])

    # -- comments --------------------------------------------------------
    def comments(self, post_id: str, limit: int = 100) -> list[dict]:
        fields = (
            "id,message,from,created_time,permalink_url,parent,"
            "comments{id,message,from,created_time}"
        )
        try:
            data = self.get(f"{post_id}/comments", filter="stream", fields=fields, limit=limit)
        except GraphError:
            # filter=stream is not accepted on every version / post type.
            data = self.get(f"{post_id}/comments", fields=fields, limit=limit)
        return data.get("data", [])

    def reply_to_comment(self, comment_id: str, message: str) -> dict:
        return self.post(f"{comment_id}/replies", message=message)

    # -- metrics ---------------------------------------------------------
    def post_with_metrics(self, post_id: str) -> dict:
        return self.get(
            post_id,
            fields=(
                "id,created_time,permalink_url,message,shares,"
                "reactions.summary(true).limit(0),comments.summary(true).limit(0)"
            ),
        )

    def insights(self, post_id: str, metrics: str = "post_impressions,post_engaged_users"):
        """Optional extras. Not every post type/version supports every metric."""
        try:
            return self.get(f"{post_id}/insights", metric=metrics)
        except GraphError:
            return None
