"""Gemini API client. REST only, no SDK, so it stays light and portable."""

from __future__ import annotations

import json
import re
import time

import requests

from . import config

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class BrainError(RuntimeError):
    pass


def _call(
    prompt: str,
    *,
    model: str,
    temperature: float = 0.8,
    max_tokens: int = 1024,
    json_mode: bool = False,
    retries: int = 4,
) -> str:
    api_key = config.env("GEMINI_API_KEY")
    if not api_key:
        raise BrainError("GEMINI_API_KEY is not set")

    generation = {"temperature": temperature, "maxOutputTokens": max_tokens}
    if json_mode:
        generation["responseMimeType"] = "application/json"

    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": generation,
    }
    url = f"{BASE}/{model}:generateContent"

    last_status = None
    for attempt in range(retries):
        try:
            resp = requests.post(url, params={"key": api_key}, json=body, timeout=60)
        except requests.RequestException as exc:
            if attempt == retries - 1:
                raise BrainError(f"Network error talking to Gemini: {exc}") from exc
            time.sleep(min(30, 4 * 2**attempt))
            continue

        if resp.status_code == 200:
            data = resp.json()
            try:
                parts = data["candidates"][0]["content"]["parts"]
            except (KeyError, IndexError):
                raise BrainError(f"Unexpected Gemini response: {json.dumps(data)[:400]}")
            text = "".join(part.get("text", "") for part in parts).strip()
            if not text:
                raise BrainError("Gemini returned an empty answer")
            return text

        last_status = resp.status_code
        # 429 = quota, 5xx = transient. Both deserve a backoff, not a crash.
        if resp.status_code in (429, 500, 502, 503, 504):
            retry_after = resp.headers.get("Retry-After")
            wait = float(retry_after) if retry_after and retry_after.isdigit() else min(60, 5 * 2**attempt)
            time.sleep(wait)
            continue
        raise BrainError(f"Gemini {resp.status_code}: {resp.text[:300]}")

    raise BrainError(f"Gemini retries exhausted (last status {last_status})")


def text(prompt: str, cfg: dict) -> str:
    ai = cfg["ai"]
    return _call(
        prompt,
        model=ai["model"],
        temperature=float(ai.get("temperature", 0.8)),
        max_tokens=int(ai.get("max_output_tokens", 1024)),
    )


def json_object(prompt: str, cfg: dict) -> dict:
    ai = cfg["ai"]
    raw = _call(
        prompt,
        model=ai["model"],
        temperature=float(ai.get("temperature", 0.8)),
        max_tokens=int(ai.get("max_output_tokens", 1024)),
        json_mode=True,
    )
    return _parse_json(raw)


def _parse_json(raw: str) -> dict:
    raw = raw.strip()
    # Models sometimes wrap JSON in a markdown fence even in JSON mode.
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", raw, re.S)
    if fence:
        raw = fence.group(1)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end > start:
            return json.loads(raw[start : end + 1])
        raise BrainError(f"Gemini did not return JSON: {raw[:300]}")
