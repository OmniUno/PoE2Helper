"""Refresh the local data cache from upstream.

Run explicitly — once per league or patch — never on a timer:

    python -m poe2helper.refresh [--force]
"""

from __future__ import annotations

import argparse
import sys

from .cache import load_meta, save_meta
from .sources import derive, repoe, tradedata, tree


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="poe2helper.refresh", description=__doc__)
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-download even if upstream reports no change",
    )
    args = parser.parse_args(argv)

    # --- Mods and bases (RePoE-fork) ---
    version = repoe.upstream_version()
    print(f"RePoE-fork PoE2 game version: {version or 'unknown'}")

    changed = repoe.fetch_all(force=args.force)
    for name, did_change in changed.items():
        print(f"  {name}: {'updated' if did_change else 'unchanged'}")

    if any(changed.values()) or args.force:
        print("  deriving per-item-class data...")
        summary = derive.build_all()
        total_bases = sum(c["bases"] for c in summary.values())
        total_mods = sum(c["mods"] for c in summary.values())
        print(f"  -> {len(summary)} classes, {total_bases} bases, {total_mods} mods")
    else:
        print("  no change; derived data left alone")

    # --- Passive tree (GGG's own export) ---
    print("\nPassive skill tree:")
    tree_changed = tree.fetch_tree(force=args.force)
    if tree_changed or args.force:
        counts = tree.build()
        print(f"  -> {counts['nodes']} meaningful nodes of {counts['nodes_raw']}, "
              f"{counts['classes']} classes")
    else:
        print("  unchanged")

    # --- Trade site reference data ---
    print("\nTrade reference data:")
    trade_changed = tradedata.fetch_all(force=args.force)
    for name, did_change in trade_changed.items():
        print(f"  {name}: {'updated' if did_change else 'unchanged'}")
    if any(trade_changed.values()) or args.force:
        counts = tradedata.build()
        print(f"  -> {counts['stats']} stats, {counts['trade_categories']} categories, "
              f"{counts['uniques']} uniques")
        print(f"  -> current league: {counts['current_league']}")

    meta = load_meta()
    meta["repoe_game_version"] = version
    save_meta(meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
