"""Import products from the page's Zatiq storefront.

Zatiq renders a `Product` JSON-LD block on every product page, which gives us
name, price, currency, image and description without scraping fragile HTML.
Product URLs come from the store sitemap.

Usage:
    python -m agents.import_products
"""

from __future__ import annotations

import html as htmllib
import json
import re
import sys

import requests

from . import config, memory

USER_AGENT = "MaveroAgent/1.0 (+https://github.com/samlen4134-create/mavero-agent)"
TIMEOUT = 15
MAX_PRODUCTS = 25


def _get(url: str) -> str:
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.text


def product_urls(site: str) -> list[str]:
    xml = _get(site.rstrip("/") + "/sitemap.xml")
    urls = re.findall(r"<loc>\s*(.*?)\s*</loc>", xml)
    unique = []
    for url in urls:
        if "/products/" in url and url not in unique:
            unique.append(url)
    return unique


def parse_product(url: str) -> dict | None:
    page = _get(url)
    blocks = re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        page,
        re.S | re.I,
    )
    for block in blocks:
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "Product":
                return item
    return None


def clean_description(raw: str) -> str:
    text = htmllib.unescape(raw or "")
    # The store repeats "Product name: ... Description" at the start.
    text = re.sub(r"^\s*product name:.*?\bdescription\b", "", text, flags=re.S | re.I)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:1200]


def to_product(url: str, item: dict) -> dict | None:
    offers = item.get("offers") or {}
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    price = offers.get("price")
    if price is None:
        return None
    currency = offers.get("priceCurrency") or "BDT"
    try:
        price_text = f"{int(float(price))} {currency}"
    except (TypeError, ValueError):
        price_text = f"{price} {currency}"

    image = item.get("image") or ""
    if isinstance(image, list):
        image = image[0] if image else ""

    name = htmllib.unescape(item.get("name") or "").strip()
    if not name:
        return None

    return {
        "id": str(item.get("sku") or url.rsplit("-", 1)[-1]),
        "name": name,
        "price": price_text,
        "description": clean_description(item.get("description")),
        "offer": "",
        "url": url,
        "image_url": image,
        "source": "zatiq",
    }


def main() -> None:
    cfg = config.load()
    changed = False

    for page in config.pages(cfg):
        site = (page.get("import_url") or "").strip()
        if not site:
            continue

        try:
            urls = product_urls(site)
        except requests.RequestException as exc:
            print(f"[import] Could not read sitemap for {site}: {exc}")
            continue

        products, skipped = [], []
        for url in urls[:MAX_PRODUCTS]:
            try:
                item = parse_product(url)
                product = to_product(url, item) if item else None
            except requests.RequestException as exc:
                print(f"[import] {url}: {exc}")
                product = None
            if product:
                products.append(product)
            else:
                skipped.append(url)
        if len(urls) > MAX_PRODUCTS:
            print(f"[import] {len(urls) - MAX_PRODUCTS} extra product URLs skipped (cap {MAX_PRODUCTS}).")

        if not products:
            print(f"[import] No products found for {site}; keeping the existing list.")
            continue

        target = page.get("products_file", "data/products.json")
        current = memory.load(target, {"products": []})
        if current.get("products") == products:
            print(f"[import] {len(products)} products already up to date.")
            continue

        memory.save(target, {"products": products})
        changed = True
        print(f"[import] {len(products)} products imported, {len(skipped)} skipped.")
        for product in products:
            print(f"[import]   - {product['id']} | {product['price']} | {product['name'][:70]}")

    if not changed:
        print("[import] Nothing to update.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - workflow needs a readable failure
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
