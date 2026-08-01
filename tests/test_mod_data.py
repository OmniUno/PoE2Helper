"""Checks on the derived mod/base data.

Upstream changes every patch, so these assert invariants and relationships rather
than exact values. The one thing pinned exactly is the spawn-weight derivation:
dropping per-base mod lists is only safe if it reproduces upstream exactly.
"""

from __future__ import annotations

import pytest

from poe2helper.cache import read_json
from poe2helper.paths import BASES_DIR, MODS_DIR, RAW_DIR
from poe2helper.sources import repoe
from poe2helper.sources.derive import EQUIPMENT_CLASSES, can_spawn, slug

CORE_CLASSES = ["Gloves", "Body Armours", "Helmets", "Boots", "Rings", "Amulets", "Belts"]


def load_class(item_class: str) -> tuple[dict, dict]:
    name = slug(item_class)
    return read_json(MODS_DIR / f"{name}.json"), read_json(BASES_DIR / f"{name}.json")


@pytest.mark.parametrize("item_class", CORE_CLASSES)
def test_core_classes_present_and_populated(item_class: str) -> None:
    mods_doc, bases_doc = load_class(item_class)
    assert mods_doc["item_class"] == item_class
    assert bases_doc["item_class"] == item_class
    assert len(mods_doc["mods"]) > 50, "suspiciously few mods"
    assert len(bases_doc["bases"]) > 5, "suspiciously few bases"


def test_every_equipment_class_derived() -> None:
    for item_class in EQUIPMENT_CLASSES:
        name = slug(item_class)
        assert (MODS_DIR / f"{name}.json").exists(), f"missing mods for {item_class}"
        assert (BASES_DIR / f"{name}.json").exists(), f"missing bases for {item_class}"


def test_mod_records_are_well_formed() -> None:
    mods_doc, _ = load_class("Gloves")
    for mod_id, mod in mods_doc["mods"].items():
        assert mod["id"] == mod_id
        assert mod["affix"] in {"prefix", "suffix", "corrupted", "unique", "implicit"}, mod["affix"]
        assert isinstance(mod["spawn_weights"], list)
        for stat in mod["stats"]:
            assert stat["id"]


def test_known_life_mod_resolves() -> None:
    """A maximum-life mod must exist on body armour and carry a usable stat range."""
    mods_doc, _ = load_class("Body Armours")
    life = [
        m
        for m in mods_doc["mods"].values()
        if any(s["id"] == "base_maximum_life" for s in m["stats"])
    ]
    assert life, "no base_maximum_life mod on body armours"
    top = max(life, key=lambda m: m["required_level"])
    assert top["affix"] == "prefix"
    assert top["stats"][0]["max"] >= top["stats"][0]["min"] > 0


def test_bases_carry_tags_for_spawn_matching() -> None:
    """Every base needs tags, or can_spawn() silently returns nothing for it."""
    for item_class in CORE_CLASSES:
        _, bases_doc = load_class(item_class)
        for base_id, base in bases_doc["bases"].items():
            assert base["tags"], f"{base_id} has no tags"


def test_spawn_weight_matching_finds_mods_for_every_base() -> None:
    for item_class in CORE_CLASSES:
        mods_doc, bases_doc = load_class(item_class)
        mods = mods_doc["mods"]
        for base_id, base in bases_doc["bases"].items():
            tags = set(base["tags"])
            matched = [m for m in mods.values() if can_spawn(m, tags)]
            assert matched, f"{base_id} matched no mods at all"


@pytest.mark.skipif(
    not (RAW_DIR / "repoe/mods_by_base.json").exists(),
    reason="raw RePoE dump not present (cache/ is gitignored); run the refresh first",
)
def test_spawn_weight_derivation_reproduces_upstream_exactly() -> None:
    """The load-bearing check: derived == upstream, with no missing and no extra mods.

    We drop upstream's per-base mod lists to keep the repo small. That is only valid
    if can_spawn() reconstructs them precisely.
    """
    mods_by_base = repoe.load("repoe/mods_by_base.json")
    raw_mods = repoe.load("repoe/mods.json")

    checked = 0
    for item_class in EQUIPMENT_CLASSES:
        entry = mods_by_base.get(item_class)
        if not entry:
            continue
        # Candidate pool = every mod upstream associates with this class.
        pool: set[str] = set()
        for group in entry.values():
            for groups in (group.get("mods") or {}).values():
                for ids in groups.values():
                    pool.update(i for i in ids if i in raw_mods)

        _, bases_doc = load_class(item_class)
        for tagset, group in entry.items():
            expected: set[str] = set()
            for groups in (group.get("mods") or {}).values():
                for ids in groups.values():
                    expected.update(i for i in ids if i in raw_mods)

            if not expected:
                # Uncraftable bases; we exclude them rather than derive a pool.
                for base_id in group.get("bases") or []:
                    assert base_id not in bases_doc["bases"], (
                        f"{base_id} has no upstream mod pool but was kept"
                    )
                continue

            tags = set(tagset.split(","))
            derived = {mid for mid in pool if can_spawn(raw_mods[mid], tags)}
            assert derived == expected, (
                f"{item_class} / {tagset}: "
                f"missing={sorted(expected - derived)[:5]} extra={sorted(derived - expected)[:5]}"
            )
            checked += 1

    assert checked > 400, f"only checked {checked} tagsets"
