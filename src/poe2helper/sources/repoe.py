"""RePoE-fork: mod/base data datamined from the PoE2 game files, published as JSON.

Primary source for "what can roll on this slot". Updated within about a day of each
patch. See https://repoe-fork.github.io/poe2/ for the current game version.
"""

from __future__ import annotations

import re

from ..cache import fetch, read_json

BASE_URL = "https://repoe-fork.github.io/poe2"
INDEX_URL = f"{BASE_URL}/"

# name -> upstream path. Names double as the cache/raw filenames.
FILES: dict[str, str] = {
    "repoe/mods.json": "mods.json",
    "repoe/mods_by_base.json": "mods_by_base.json",
    "repoe/base_items.json": "base_items.json",
    "repoe/item_classes.json": "item_classes.json",
    "repoe/tags.json": "tags.json",
}


def fetch_all(*, force: bool = False) -> dict[str, bool]:
    """Download every RePoE file we depend on. Returns name -> whether it changed."""
    return {
        name: fetch(f"{BASE_URL}/{path}", name, force=force).changed
        for name, path in FILES.items()
    }


def load(name: str):
    """Read one previously-fetched raw file."""
    from ..paths import RAW_DIR

    return read_json(RAW_DIR / name)


def upstream_version() -> str | None:
    """Scrape the PoE2 game version RePoE-fork advertises on its index page."""
    result = fetch(INDEX_URL, "repoe/index.html", force=True)
    html = result.path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"PoE2\s*version\s*([0-9.]+)", html, re.IGNORECASE)
    return match.group(1) if match else None
