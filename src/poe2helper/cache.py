"""Polite, cache-aware fetching of upstream data files.

Every fetch is explicitly triggered by the user (via the poe2-refresh-data skill),
never on a timer. Conditional requests mean a refresh that finds nothing new costs
one 304 rather than a full download.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .paths import META_FILE, RAW_DIR, ensure_dirs

# GGG and poe.ninja both ask that tools identify themselves with a contact address.
# We never spoof a browser User-Agent on a scripted request.
_REPO_URL = "https://github.com/OmniUno/PoE2Helper"


def user_agent() -> str:
    """Honest, identifying User-Agent. Set POE2HELPER_CONTACT to add a contact address."""
    from . import __version__

    contact = os.environ.get("POE2HELPER_CONTACT")
    suffix = f"; contact: {contact}" if contact else ""
    return f"PoE2Helper/{__version__} (+{_REPO_URL}{suffix})"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_meta() -> dict[str, Any]:
    if not META_FILE.exists():
        return {"sources": {}}
    return json.loads(META_FILE.read_text(encoding="utf-8"))


def save_meta(meta: dict[str, Any]) -> None:
    ensure_dirs()
    write_json(META_FILE, meta)


def write_json(path: Path, obj: Any) -> None:
    """Write JSON in a git-friendly form: sorted keys, 2-space indent, LF, trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass
class FetchResult:
    path: Path
    url: str
    changed: bool
    status: int
    size: int


def fetch(url: str, name: str, *, force: bool = False, timeout: float = 120.0) -> FetchResult:
    """Download `url` into cache/raw/<name>, using a conditional request when we can.

    Returns changed=False when the server answered 304 and the cached copy still stands.
    """
    ensure_dirs()
    dest = RAW_DIR / name
    meta = load_meta()
    entry = meta["sources"].get(name, {})

    headers = {"User-Agent": user_agent(), "Accept-Encoding": "gzip, deflate"}
    if not force and dest.exists():
        if etag := entry.get("etag"):
            headers["If-None-Match"] = etag
        if last_modified := entry.get("last_modified"):
            headers["If-Modified-Since"] = last_modified

    with httpx.Client(follow_redirects=True, timeout=timeout) as client:
        response = client.get(url, headers=headers)

    if response.status_code == 304 and dest.exists():
        entry["checked_at"] = _now()
        meta["sources"][name] = entry
        save_meta(meta)
        return FetchResult(dest, url, changed=False, status=304, size=dest.stat().st_size)

    response.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(response.content)

    meta["sources"][name] = {
        "url": url,
        "fetched_at": _now(),
        "checked_at": _now(),
        "etag": response.headers.get("etag"),
        "last_modified": response.headers.get("last-modified"),
        "size": len(response.content),
    }
    save_meta(meta)
    return FetchResult(dest, url, changed=True, status=response.status_code, size=len(response.content))
