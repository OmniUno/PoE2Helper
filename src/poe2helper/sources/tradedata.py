"""GGG trade site static reference data.

These four endpoints are unauthenticated static lookup tables — the stat ids, base
types and filter definitions the trade UI itself is built from. We need them to turn
a mod we found in RePoE into something the trade site can actually search for.

Undocumented, so we treat them as amber-tier: fetched once per league on explicit
request, never polled, always with an honest User-Agent.
"""

from __future__ import annotations

from typing import Any

from ..cache import fetch, read_json, write_json
from ..paths import RAW_DIR, TRADE_DIR

BASE_URL = "https://www.pathofexile.com/api/trade2/data"

FILES: dict[str, str] = {
    "trade/stats.json": "stats",
    "trade/items.json": "items",
    "trade/filters.json": "filters",
    "trade/leagues.json": "leagues",
}


# RePoE item class -> the trade site's `type_filters.category` option id.
# Verified against the live option list by tests/test_trade_data.py.
CLASS_TO_TRADE_CATEGORY: dict[str, str] = {
    "Helmets": "armour.helmet",
    "Body Armours": "armour.chest",
    "Gloves": "armour.gloves",
    "Boots": "armour.boots",
    "Quivers": "armour.quiver",
    "Shields": "armour.shield",
    "Foci": "armour.focus",
    "Bucklers": "armour.buckler",
    "Amulets": "accessory.amulet",
    "Belts": "accessory.belt",
    "Rings": "accessory.ring",
    "One Hand Swords": "weapon.onesword",
    "One Hand Axes": "weapon.oneaxe",
    "One Hand Maces": "weapon.onemace",
    "Daggers": "weapon.dagger",
    "Claws": "weapon.claw",
    "Spears": "weapon.spear",
    "Flails": "weapon.flail",
    "Two Hand Swords": "weapon.twosword",
    "Two Hand Axes": "weapon.twoaxe",
    "Two Hand Maces": "weapon.twomace",
    "Quarterstaves": "weapon.warstaff",
    "Bows": "weapon.bow",
    "Crossbows": "weapon.crossbow",
    "Wands": "weapon.wand",
    "Sceptres": "weapon.sceptre",
    "Staves": "weapon.staff",
    "Jewels": "jewel",
    "Charms": "flask.charm",
    "Life Flasks": "flask.life",
    "Mana Flasks": "flask.mana",
}


def fetch_all(*, force: bool = False) -> dict[str, bool]:
    return {
        name: fetch(f"{BASE_URL}/{path}", name, force=force).changed
        for name, path in FILES.items()
    }


def load(name: str) -> Any:
    return read_json(RAW_DIR / name)


def current_league(raw_leagues: dict[str, Any] | None = None) -> str | None:
    """The current temporary softcore league.

    Never hardcode this — it changes every few months. Standard/Hardcore are permanent
    and Hardcore/Ruthless variants are prefixed, so the first plain entry is the one.
    """
    raw = raw_leagues if raw_leagues is not None else load("trade/leagues.json")
    permanent = {"Standard", "Hardcore"}
    for league in raw.get("result", []):
        league_id = league.get("id", "")
        if league_id in permanent:
            continue
        if league_id.startswith(("HC ", "Hardcore ", "Ruthless ", "SSF ")):
            continue
        return league_id
    return None


def build() -> dict[str, Any]:
    """Derive committed trade reference data."""
    stats_raw = load("trade/stats.json")
    items_raw = load("trade/items.json")
    leagues_raw = load("trade/leagues.json")
    filters_raw = load("trade/filters.json")

    # stat id -> {text, type}. Flattened from the grouped form the API returns so we
    # can look a stat up directly by its id.
    stats: dict[str, dict[str, str]] = {}
    groups: dict[str, int] = {}
    for group in stats_raw.get("result", []):
        group_id = group.get("id", "")
        entries = group.get("entries", [])
        groups[group_id] = len(entries)
        for entry in entries:
            stats[entry["id"]] = {
                "text": entry.get("text", ""),
                "type": entry.get("type", group_id),
            }

    # Searchable base types, by trade category (e.g. "armour.gloves").
    categories: dict[str, list[str]] = {}
    uniques: dict[str, str] = {}
    for group in items_raw.get("result", []):
        group_id = group.get("id", "")
        names: list[str] = []
        for entry in group.get("entries", []):
            type_name = entry.get("type")
            if entry.get("flags", {}).get("unique"):
                if entry.get("name"):
                    uniques[entry["name"]] = type_name or ""
                continue
            if type_name:
                names.append(type_name)
        if names:
            categories[group_id] = sorted(set(names))

    leagues = [
        {"id": entry.get("id"), "realm": entry.get("realm"), "text": entry.get("text")}
        for entry in leagues_raw.get("result", [])
    ]

    # Which filters the trade site accepts, and the valid values for the option-typed
    # ones. This is what keeps our generated queries legal.
    filter_groups: dict[str, dict[str, Any]] = {}
    trade_categories: dict[str, str] = {}
    for group in filters_raw.get("result", []):
        group_id = group.get("id", "")
        entries: dict[str, Any] = {}
        for filt in group.get("filters", []):
            filter_id = filt.get("id")
            options = filt.get("option", {}).get("options", [])
            entries[filter_id] = {
                "text": filt.get("text", ""),
                "options": [o["id"] for o in options if o.get("id")],
            }
            if group_id == "type_filters" and filter_id == "category":
                trade_categories = {
                    o["id"]: o.get("text", "") for o in options if o.get("id")
                }
        filter_groups[group_id] = entries

    write_json(TRADE_DIR / "stats.json", {"stats": stats, "group_counts": groups})
    write_json(TRADE_DIR / "items.json", {"base_types": categories, "uniques": uniques})
    write_json(
        TRADE_DIR / "filters.json",
        {
            "groups": filter_groups,
            "categories": trade_categories,
            "class_to_category": CLASS_TO_TRADE_CATEGORY,
        },
    )
    write_json(
        TRADE_DIR / "leagues.json",
        {"leagues": leagues, "current": current_league(leagues_raw)},
    )
    return {
        "stats": len(stats),
        "base_type_groups": len(categories),
        "uniques": len(uniques),
        "trade_categories": len(trade_categories),
        "leagues": len(leagues),
        "current_league": current_league(leagues_raw),
    }
