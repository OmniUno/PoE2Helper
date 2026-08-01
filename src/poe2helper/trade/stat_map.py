"""Bridge RePoE mods to trade-site stat ids.

The two live in different namespaces — RePoE keys mods like `IncreasedLife5`, the
trade site like `explicit.stat_3299347043` — and there is no shared identifier. The
only thing both publish is the rendered mod text, so we match on that.

RePoE text carries the game's inline markup and literal roll ranges:

    "Adds (3-4) to (5-8) [Cold] damage to [Attack|Attacks]"

while the trade site shows the resolved, placeholder form:

    "Adds # to # Cold Damage to Attacks"

`normalise()` collapses both to a common key.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from ..cache import read_json
from ..paths import TRADE_DIR

# [Cold] -> Cold;  [Attack|Attacks] -> Attacks  (the part after | is the display form)
_MARKUP = re.compile(r"\[([^\]]+)\]")
# A literal roll or range, with any sign that belongs to it: 5, 2.1, +(3-4), (2.1-3),
# (-25--10). The leading sign is consumed because the trade site's "#" placeholder
# stands in for it too: RePoE "+(4-7)% to Chaos Resistance" is trade "#% to Chaos
# Resistance". Leaving the "+" behind is what made most mods fail to match.
_NUMBER = re.compile(r"[+-]?\(?-?\d+(?:\.\d+)?(?:\s*-\s*-?\d+(?:\.\d+)?)?\)?")
_WHITESPACE = re.compile(r"\s+")


def _resolve_markup(match: re.Match[str]) -> str:
    body = match.group(1)
    return body.rsplit("|", 1)[-1] if "|" in body else body


def normalise(text: str) -> str:
    """Reduce a mod's rendered text to a form comparable across both sources."""
    text = _MARKUP.sub(_resolve_markup, text)
    text = _NUMBER.sub("#", text)
    text = text.replace("\r\n", "\n").replace("\n", " ")
    text = _WHITESPACE.sub(" ", text)
    return text.strip().lower()


@lru_cache(maxsize=1)
def _index() -> dict[str, list[dict[str, str]]]:
    """normalised text -> the trade stats that render that way."""
    stats = read_json(TRADE_DIR / "stats.json")["stats"]
    index: dict[str, list[dict[str, str]]] = {}
    for stat_id, stat in stats.items():
        key = normalise(stat["text"])
        index.setdefault(key, []).append({"id": stat_id, "type": stat["type"], "text": stat["text"]})
    return index


# Which stat namespace to prefer when a text renders identically in several.
_TYPE_PREFERENCE = ("explicit", "implicit", "rune", "fractured", "crafted", "enchant")


def lookup(text: str, *, prefer: str = "explicit") -> dict[str, str] | None:
    """Find the trade stat matching a rendered mod text, or None."""
    candidates = _index().get(normalise(text))
    if not candidates:
        return None
    order = (prefer, *(t for t in _TYPE_PREFERENCE if t != prefer))
    for stat_type in order:
        for candidate in candidates:
            if candidate["type"] == stat_type:
                return candidate
    return candidates[0]


def stat_ids_for_mod(mod: dict[str, Any], *, prefer: str = "explicit") -> list[str] | None:
    """Trade stat ids for one derived RePoE mod, or None if it isn't fully searchable.

    Hybrid mods are a single RePoE entry whose text spans two lines — "+12 to Armour"
    and "+7 to maximum Energy Shield" — but the trade site indexes each line as its own
    stat. So we try the whole text first, then fall back to matching line by line, and
    only claim a match when every line resolves.
    """
    text = mod.get("text") or ""
    if not text:
        return None

    whole = lookup(text, prefer=prefer)
    if whole:
        return [whole["id"]]

    lines = [line for line in text.replace("\r\n", "\n").split("\n") if line.strip()]
    if len(lines) < 2:
        return None

    matches = [lookup(line, prefer=prefer) for line in lines]
    if all(matches):
        return [m["id"] for m in matches if m]
    return None


def stat_id_for_mod(mod: dict[str, Any], *, prefer: str = "explicit") -> str | None:
    """The single trade stat id for a mod, or None for unmatched and hybrid mods."""
    ids = stat_ids_for_mod(mod, prefer=prefer)
    return ids[0] if ids and len(ids) == 1 else None


def coverage(mods: dict[str, dict[str, Any]]) -> tuple[int, int, list[str]]:
    """(matched, total, sample of unmatched texts) — used by tests and diagnostics."""
    matched = 0
    unmatched: list[str] = []
    for mod in mods.values():
        if stat_ids_for_mod(mod):
            matched += 1
        elif len(unmatched) < 20:
            unmatched.append(mod.get("text") or "")
    return matched, len(mods), unmatched
