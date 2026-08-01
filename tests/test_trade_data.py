"""Checks on the derived trade reference data and the passive tree."""

from __future__ import annotations

import pytest

from poe2helper.cache import read_json
from poe2helper.paths import MODS_DIR, TRADE_DIR, TREE_DIR
from poe2helper.sources.derive import EQUIPMENT_CLASSES, slug
from poe2helper.sources.tradedata import CLASS_TO_TRADE_CATEGORY
from poe2helper.trade import stat_map


@pytest.fixture(scope="module")
def filters() -> dict:
    return read_json(TRADE_DIR / "filters.json")


@pytest.fixture(scope="module")
def stats() -> dict:
    return read_json(TRADE_DIR / "stats.json")["stats"]


def test_every_equipment_class_maps_to_a_trade_category() -> None:
    """A class we can't map is a class we can't price-check."""
    missing = [c for c in EQUIPMENT_CLASSES if c not in CLASS_TO_TRADE_CATEGORY]
    assert not missing, f"unmapped equipment classes: {missing}"


def test_mapped_categories_exist_on_the_trade_site(filters: dict) -> None:
    """Guards against GGG renaming a category out from under us."""
    live = set(filters["categories"])
    for item_class, category in CLASS_TO_TRADE_CATEGORY.items():
        assert category in live, f"{item_class} -> {category!r} is not a live category"


def test_no_two_classes_share_a_category() -> None:
    seen: dict[str, str] = {}
    for item_class, category in CLASS_TO_TRADE_CATEGORY.items():
        assert category not in seen, f"{item_class} collides with {seen[category]}"
        seen[category] = item_class


def test_query_filter_groups_present(filters: dict) -> None:
    """The filter groups our query builder writes into must all exist."""
    groups = filters["groups"]
    for required in ("type_filters", "req_filters", "misc_filters", "trade_filters"):
        assert required in groups, f"missing filter group {required}"
    assert "category" in groups["type_filters"]
    assert "lvl" in groups["req_filters"]


def test_stats_lookup_is_flat_and_typed(stats: dict) -> None:
    assert len(stats) > 5000, "stat table looks truncated"
    # The pseudo stats we lean on for upgrade comparisons.
    for stat_id in ("pseudo.pseudo_total_life", "pseudo.pseudo_total_chaos_resistance"):
        assert stat_id in stats, f"{stat_id} missing"
        assert stats[stat_id]["text"]
    # Ids are prefixed by their group; that prefix is what the trade API expects.
    assert all("." in stat_id for stat_id in list(stats)[:200])


def test_current_league_is_resolved_not_hardcoded() -> None:
    leagues = read_json(TRADE_DIR / "leagues.json")
    current = leagues["current"]
    assert current, "no current league resolved"
    assert current not in {"Standard", "Hardcore"}, "resolved a permanent league"
    assert current in {league["id"] for league in leagues["leagues"]}


GEAR_CLASSES = [
    "Gloves", "Body Armours", "Helmets", "Boots",
    "Rings", "Amulets", "Belts", "Shields", "Bows", "Quivers",
]


def test_stat_normalisation_handles_repoe_markup() -> None:
    """The two quirks that made naive matching fail: inline markup and the leading sign."""
    # [Attack|Attacks] renders as its display half; ranges and their sign become "#".
    assert (
        stat_map.normalise("Adds (3-4) to (5-8) [Cold] damage to [Attack|Attacks]")
        == "adds # to # cold damage to attacks"
    )
    # RePoE writes "+(4-7)%", the trade site writes "#%" — the sign is inside the token.
    assert (
        stat_map.normalise("+(4-7)% to [Resistances|Chaos Resistance]")
        == stat_map.normalise("#% to Chaos Resistance")
    )


def test_known_mod_resolves_to_the_expected_trade_stat() -> None:
    match = stat_map.lookup("+(4-7)% to [Resistances|Chaos Resistance]")
    assert match is not None
    assert match["id"] == "explicit.stat_2923486259"
    assert match["type"] == "explicit"


def test_hybrid_mods_resolve_to_one_stat_per_line() -> None:
    """A two-line RePoE mod is two separate stats on the trade site."""
    hybrid = {"text": "+(9-16) to [Armour|Armour]\n+(5-8) to maximum [EnergyShield|Energy Shield]"}
    ids = stat_map.stat_ids_for_mod(hybrid)
    assert ids is not None and len(ids) == 2, f"expected two stat ids, got {ids}"
    assert len({*ids}) == 2


@pytest.mark.parametrize("item_class", GEAR_CLASSES)
def test_gear_mods_are_searchable_on_the_trade_site(item_class: str) -> None:
    """Without this mapping there is no price check, so hold it to a high bar."""
    mods = read_json(MODS_DIR / f"{slug(item_class)}.json")["mods"]
    matched, total, unmatched = stat_map.coverage(mods)
    ratio = matched / total
    assert ratio >= 0.90, (
        f"{item_class}: only {matched}/{total} ({ratio:.1%}) mods map to a trade stat; "
        f"unmatched e.g. {unmatched[:3]}"
    )


def test_tree_nodes_and_classes() -> None:
    nodes = read_json(TREE_DIR / "nodes.json")["nodes"]
    classes = read_json(TREE_DIR / "classes.json")["classes"]

    assert len(nodes) > 4000
    assert len(classes) == 12, "PoE2 exports 12 classes (6 legacy placeholders + 6 live)"

    # PoE2's own classes carry ascendancies; the legacy PoE1 placeholders don't.
    with_asc = [c for c in classes if c["ascendancies"]]
    assert len(with_asc) >= 6, "expected at least the six PoE2 classes to have ascendancies"

    notables = [n for n in nodes.values() if n.get("isNotable")]
    keystones = [n for n in nodes.values() if n.get("isKeystone")]
    assert len(notables) > 100
    assert len(keystones) > 10

    # Connectivity must survive slimming, or path costing is impossible.
    assert any(n["out"] or n["in"] for n in nodes.values())


def test_tree_edges_reference_known_nodes() -> None:
    nodes = read_json(TREE_DIR / "nodes.json")["nodes"]
    ids = set(nodes)
    dangling = 0
    for node in nodes.values():
        for neighbour in node["out"]:
            if neighbour not in ids:
                dangling += 1
    # Some edges point at layout-only nodes we dropped; just guard against wholesale loss.
    total = sum(len(n["out"]) for n in nodes.values())
    assert total > 1000
    assert dangling < total * 0.5, f"{dangling}/{total} edges dangle"
