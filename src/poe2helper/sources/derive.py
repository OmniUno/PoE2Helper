"""Turn bulky raw RePoE dumps into slim, per-item-class JSON that we commit.

Raw `mods.json` alone is ~13 MB and churns every patch, so committing it would bloat
git badly. Instead we keep only the equipment classes we actually reason about, split
one file per class, normalised so a mod's text appears once rather than once per base.
"""

from __future__ import annotations

import re
from typing import Any

from ..cache import write_json
from ..paths import BASES_DIR, MODS_DIR
from . import repoe

# The classes that can occupy a gear slot. Everything else in mods_by_base (currency,
# waystones, quest items, ...) is irrelevant to upgrade analysis.
EQUIPMENT_CLASSES: tuple[str, ...] = (
    # Armour
    "Helmets",
    "Body Armours",
    "Gloves",
    "Boots",
    # Jewellery
    "Rings",
    "Amulets",
    "Belts",
    # Off-hand
    "Shields",
    "Bucklers",
    "Foci",
    "Quivers",
    # One-handed weapons
    "One Hand Swords",
    "One Hand Axes",
    "One Hand Maces",
    "Daggers",
    "Claws",
    "Wands",
    "Sceptres",
    "Spears",
    "Flails",
    # Two-handed weapons
    "Two Hand Swords",
    "Two Hand Axes",
    "Two Hand Maces",
    "Quarterstaves",
    "Staves",
    "Bows",
    "Crossbows",
    # Other equippable
    "Jewels",
    "Charms",
    "Life Flasks",
    "Mana Flasks",
)


def slug(name: str) -> str:
    """'Body Armours' -> 'body_armours'. Used for per-class filenames."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _clean_properties(properties: dict[str, Any] | None) -> dict[str, Any]:
    """Drop the null-valued property keys; RePoE emits every key for every base."""
    if not properties:
        return {}
    return {k: v for k, v in properties.items() if v is not None}


def _slim_mod(mod_id: str, mod: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": mod_id,
        "name": mod.get("name") or "",
        "affix": mod.get("generation_type"),
        "group": (mod.get("groups") or [None])[0],
        "required_level": mod.get("required_level", 0),
        "text": mod.get("text") or "",
        "stats": [
            {"id": s["id"], "min": s.get("min"), "max": s.get("max")}
            for s in mod.get("stats", [])
        ],
        "tags": mod.get("implicit_tags") or [],
        # Kept in full, zero weights included: a 0 entry is an *exclusion* rule and
        # dropping it would let the mod spawn on bases it must never roll on.
        "spawn_weights": mod.get("spawn_weights", []),
    }
    if mod.get("is_essence_only"):
        out["essence_only"] = True
    return out


def can_spawn(mod: dict[str, Any], base_tags: set[str]) -> bool:
    """Whether `mod` can roll on a base carrying `base_tags`.

    The game resolves this by walking spawn_weights in order: the first entry whose
    tag the item carries decides, and a weight of 0 means "never here". A mod with no
    matching tag at all cannot spawn.
    """
    for weight in mod.get("spawn_weights", []):
        if weight["tag"] in base_tags:
            return weight["weight"] > 0
    return False


def mods_for_base(base: dict[str, Any], mods: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    """Which mod ids can roll on one base, split by affix. Derived, not stored."""
    tags = set(base.get("tags") or [])
    out: dict[str, list[str]] = {}
    for mod_id, mod in mods.items():
        if can_spawn(mod, tags):
            out.setdefault(mod["affix"] or "unknown", []).append(mod_id)
    return {affix: sorted(ids) for affix, ids in sorted(out.items())}


def build_class(
    item_class: str,
    mods_by_base: dict[str, Any],
    mods: dict[str, Any],
    base_items: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """Build (mods_doc, bases_doc) for one item class, or None if the class is absent."""
    entry = mods_by_base.get(item_class)
    if not entry:
        return None

    used_mods: dict[str, dict[str, Any]] = {}
    bases: dict[str, dict[str, Any]] = {}

    for group in entry.values():
        # Upstream gives a handful of bases an empty mod pool — unobtainable items such
        # as Ethereal Blade. They can't be crafted or traded, so drop them entirely
        # rather than let spawn-weight matching invent a mod pool for them.
        if not any((group.get("mods") or {}).values()):
            continue

        # mods: {affix: {mod_group: {mod_id: level}}}
        for groups in (group.get("mods") or {}).values():
            for mod_ids in groups.values():
                for mod_id in mod_ids:
                    if mod_id in mods:
                        used_mods.setdefault(mod_id, _slim_mod(mod_id, mods[mod_id]))

        for base_id in group.get("bases") or []:
            base = base_items.get(base_id)
            if base is None:
                continue
            bases[base_id] = {
                "id": base_id,
                "name": base.get("name") or "",
                "drop_level": base.get("drop_level", 0),
                "tags": base.get("tags") or [],
                "implicits": base.get("implicits") or [],
                "properties": _clean_properties(base.get("properties")),
                "requirements": _clean_properties(base.get("requirements")),
                "size": [base.get("inventory_width"), base.get("inventory_height")],
            }

    if not bases:
        return None

    # No per-base mod lists: which mods roll on a base is recovered from the base's
    # tags plus each mod's spawn_weights via mods_for_base(). Storing it would repeat
    # ~300 mod ids per base and inflate the committed data by an order of magnitude.
    mods_doc = {"item_class": item_class, "mods": used_mods}
    bases_doc = {"item_class": item_class, "bases": bases}
    return mods_doc, bases_doc


def build_all() -> dict[str, dict[str, int]]:
    """Derive every equipment class from the raw dumps. Returns per-class counts."""
    mods_by_base = repoe.load("repoe/mods_by_base.json")
    mods = repoe.load("repoe/mods.json")
    base_items = repoe.load("repoe/base_items.json")

    summary: dict[str, dict[str, int]] = {}
    for item_class in EQUIPMENT_CLASSES:
        built = build_class(item_class, mods_by_base, mods, base_items)
        if built is None:
            summary[item_class] = {"bases": 0, "mods": 0}
            continue
        mods_doc, bases_doc = built
        name = slug(item_class)
        write_json(MODS_DIR / f"{name}.json", mods_doc)
        write_json(BASES_DIR / f"{name}.json", bases_doc)
        summary[item_class] = {
            "bases": len(bases_doc["bases"]),
            "mods": len(mods_doc["mods"]),
        }
    return summary
