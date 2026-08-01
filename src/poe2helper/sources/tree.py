"""PoE2 passive skill tree.

Source is GGG's own export repo — the one game-data export they explicitly sanction
(their data docs otherwise state they don't provide access to in-game data).
"""

from __future__ import annotations

from typing import Any

from ..cache import fetch, read_json, write_json
from ..paths import RAW_DIR, TREE_DIR

DATA_URL = (
    "https://raw.githubusercontent.com/grindinggear/poe2-skilltree-export/main/data.json"
)
RAW_NAME = "tree/data.json"


def fetch_tree(*, force: bool = False) -> bool:
    return fetch(DATA_URL, RAW_NAME, force=force).changed


def load_raw() -> dict[str, Any]:
    return read_json(RAW_DIR / RAW_NAME)


def _slim_node(node_id: str, node: dict[str, Any]) -> dict[str, Any] | None:
    """Keep what matters for build analysis; drop rendering data (icons, sprites, art)."""
    # Nodes with no stats and no name are pure layout filler.
    name = node.get("name")
    stats = node.get("stats") or []
    if not name and not stats:
        return None

    out: dict[str, Any] = {
        "id": node_id,
        "name": name or "",
        "stats": stats,
        # Connectivity, needed to cost a path to a notable.
        "out": node.get("out") or [],
        "in": node.get("in") or [],
    }
    for flag in ("isNotable", "isKeystone", "isJewelSocket", "isMastery"):
        if node.get(flag):
            out[flag] = True
    for key in ("ascendancyId", "classStartIndex", "skill"):
        if node.get(key) is not None:
            out[key] = node[key]
    return out


def build() -> dict[str, int]:
    """Derive committed tree data from the raw export."""
    raw = load_raw()

    nodes: dict[str, Any] = {}
    for node_id, node in (raw.get("nodes") or {}).items():
        slim = _slim_node(node_id, node)
        if slim is not None:
            nodes[node_id] = slim

    classes = [
        {
            "index": i,
            "name": cls.get("name"),
            "ascendancies": [
                {"id": a.get("id"), "name": a.get("name")}
                for a in (cls.get("ascendancies") or [])
            ],
        }
        for i, cls in enumerate(raw.get("classes") or [])
    ]

    write_json(TREE_DIR / "nodes.json", {"nodes": nodes})
    write_json(
        TREE_DIR / "classes.json",
        {
            "classes": classes,
            "tree": raw.get("tree"),
            "jewel_slots": raw.get("jewelSlots") or [],
        },
    )
    return {
        "nodes": len(nodes),
        "nodes_raw": len(raw.get("nodes") or {}),
        "classes": len(classes),
    }
