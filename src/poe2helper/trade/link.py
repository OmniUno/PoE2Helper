"""Turn a TradeQuery into a link the user opens themselves.

This is the whole delivery mechanism for price checks: we compute the query, hand
over a URL, and the user clicks it. Nothing here talks to GGG.
"""

from __future__ import annotations

import json
from urllib.parse import quote
from typing import Any

from ..cache import read_json
from ..paths import TRADE_DIR
from .query import TradeQuery

TRADE_BASE = "https://www.pathofexile.com/trade2/search"


def current_league() -> str:
    """The active league, read from cached trade data rather than hardcoded."""
    league = read_json(TRADE_DIR / "leagues.json").get("current")
    if not league:
        raise RuntimeError(
            "No current league cached. Run `python -m poe2helper.refresh` first."
        )
    return league


def search_url(query: TradeQuery | dict[str, Any], league: str | None = None) -> str:
    """Shareable deep link that opens the trade site with this search pre-filled.

    `poe2` in the path is the *realm*, not the league — the league is the segment
    after it.
    """
    payload = query.to_json() if isinstance(query, TradeQuery) else query
    league = league or current_league()
    # separators: the site emits compact JSON; matching it keeps links comparable.
    encoded = quote(json.dumps(payload, separators=(",", ":")), safe="")
    return f"{TRADE_BASE}/poe2/{quote(league)}?q={encoded}"
