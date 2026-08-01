"""Well-known locations, both inside the repo and on the local machine."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Committed: slim, sorted-key JSON derived from upstream sources.
DATA_DIR = REPO_ROOT / "data"
MODS_DIR = DATA_DIR / "mods"
BASES_DIR = DATA_DIR / "bases"
TREE_DIR = DATA_DIR / "tree"
TRADE_DIR = DATA_DIR / "trade"
GUIDES_DIR = DATA_DIR / "guides"
CHARACTERS_DIR = DATA_DIR / "characters"
FILTERS_DIR = DATA_DIR / "filters"

# Provenance manifest: which upstream URL produced which file, when, at what version.
META_FILE = DATA_DIR / "meta.json"

# Gitignored: raw upstream downloads, regenerable.
CACHE_DIR = REPO_ROOT / "cache"
RAW_DIR = CACHE_DIR / "raw"


def _documents() -> Path:
    """User's Documents folder. USERPROFILE is set on Windows; fall back to ~."""
    profile = os.environ.get("USERPROFILE")
    base = Path(profile) if profile else Path.home()
    return base / "Documents"


def pob2_builds_dir() -> Path:
    """Where Path of Building 2 writes build XML."""
    return _documents() / "Path of Building 2" / "Builds"


def poe2_buildplanner_dir() -> Path:
    """GGG's official .build planner folder, watched by the game itself."""
    return _documents() / "My Games" / "Path of Exile 2" / "BuildPlanner"


def poe2_game_dir() -> Path:
    """Where the game reads loot filters from."""
    return _documents() / "My Games" / "Path of Exile 2"


def ensure_dirs() -> None:
    """Create the directories we write to. Safe to call repeatedly."""
    for path in (
        DATA_DIR,
        MODS_DIR,
        BASES_DIR,
        TREE_DIR,
        TRADE_DIR,
        GUIDES_DIR,
        CHARACTERS_DIR,
        FILTERS_DIR,
        RAW_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)
