"""Trade query construction.

The load-bearing test reproduces a real saved search the user made on the trade
site (query id `opo00EeZIl`). If our generator emits that query, the schema —
including the double-nested filter groups — is right.
"""

from __future__ import annotations

import json
from urllib.parse import parse_qs, unquote, urlparse

import pytest

from poe2helper.trade.link import search_url
from poe2helper.trade.query import StatFilter, TradeQuery

# Decoded from https://www.pathofexile.com/trade2/search/poe2/Runes%20of%20Aldur/opo00EeZIl
REFERENCE_QUERY = {
    "query": {
        "status": {"option": "securable"},
        "stats": [
            {
                "type": "and",
                "filters": [
                    {"id": "explicit.stat_3032590688", "value": {"min": 17}, "disabled": False},
                    {"id": "pseudo.pseudo_total_life", "value": {"min": 85}, "disabled": False},
                    {
                        "id": "pseudo.pseudo_total_chaos_resistance",
                        "value": {"min": 15},
                        "disabled": False,
                    },
                ],
            }
        ],
        "filters": {
            "type_filters": {"filters": {"category": {"option": "armour.gloves"}}},
            "req_filters": {"filters": {"lvl": {"max": 73}}},
        },
    },
    "sort": {"price": "asc"},
}


@pytest.fixture
def reference() -> TradeQuery:
    return TradeQuery(
        category="armour.gloves",
        status="securable",
        max_level=73,
        stats=[
            StatFilter("explicit.stat_3032590688", min=17),
            StatFilter("pseudo.pseudo_total_life", min=85),
            StatFilter("pseudo.pseudo_total_chaos_resistance", min=15),
        ],
    )


def test_reproduces_the_users_saved_search(reference: TradeQuery) -> None:
    assert reference.to_json() == REFERENCE_QUERY


def test_filter_groups_are_double_nested(reference: TradeQuery) -> None:
    """filters.<group>.filters.<field> — flattening this silently matches everything."""
    filters = reference.to_json()["query"]["filters"]
    assert set(filters) == {"type_filters", "req_filters"}
    for group in filters.values():
        assert set(group) == {"filters"}, "each group wraps its fields in a 'filters' key"


def test_stat_filters_are_a_flat_list(reference: TradeQuery) -> None:
    """Unlike filter groups, query.stats[].filters is flat."""
    stats = reference.to_json()["query"]["stats"]
    assert len(stats) == 1
    assert isinstance(stats[0]["filters"], list)
    assert all("id" in f for f in stats[0]["filters"])


def test_empty_query_omits_optional_groups() -> None:
    payload = TradeQuery().to_json()
    assert "filters" not in payload["query"]
    assert payload["query"]["stats"] == [{"type": "and", "filters": []}]
    assert payload["query"]["status"] == {"option": "online"}


def test_bounds_render_min_and_max() -> None:
    payload = TradeQuery(category="armour.gloves", min_ilvl=80, max_ilvl=86).to_json()
    ilvl = payload["query"]["filters"]["type_filters"]["filters"]["ilvl"]
    assert ilvl == {"min": 80, "max": 86}


def test_search_url_round_trips_the_query(reference: TradeQuery) -> None:
    url = search_url(reference, league="Runes of Aldur")
    parsed = urlparse(url)

    assert parsed.scheme == "https"
    assert parsed.netloc == "www.pathofexile.com"
    # poe2 is the realm segment; the league follows it.
    assert unquote(parsed.path) == "/trade2/search/poe2/Runes of Aldur"

    payload = json.loads(parse_qs(parsed.query)["q"][0])
    assert payload == REFERENCE_QUERY


def test_search_url_uses_the_cached_league_by_default(reference: TradeQuery) -> None:
    url = search_url(reference)
    assert "/trade2/search/poe2/" in url
    assert "?q=" in url
