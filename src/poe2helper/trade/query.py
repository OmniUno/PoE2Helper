"""Build PoE2 trade search queries.

We never POST these. A query is turned into a shareable `?q=` link by trade.link,
which the user opens themselves — see the ground rules in the plan. That keeps us
clear of GGG's Terms of Use §7.3 (automated software) and §7.6 (data extraction).

Schema note: filter groups are doubly nested — `filters.<group>.filters.<field>` —
but `query.stats[].filters` is a flat list. Getting that wrong silently returns
every item in the league rather than erroring.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Status = Literal["online", "any", "securable", "available"]


@dataclass(frozen=True)
class StatFilter:
    """One stat requirement, e.g. at least 85 total life."""

    id: str
    min: float | None = None
    max: float | None = None
    disabled: bool = False

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {"id": self.id}
        value: dict[str, float] = {}
        if self.min is not None:
            value["min"] = self.min
        if self.max is not None:
            value["max"] = self.max
        if value:
            out["value"] = value
        out["disabled"] = self.disabled
        return out


@dataclass
class TradeQuery:
    """A trade search, in the shape the site expects."""

    category: str | None = None
    stats: list[StatFilter] = field(default_factory=list)
    stat_group: Literal["and", "if", "count", "not"] = "and"
    status: Status = "online"
    name: str | None = None
    type: str | None = None
    rarity: str | None = None
    min_ilvl: int | None = None
    max_ilvl: int | None = None
    max_level: int | None = None
    max_str: int | None = None
    max_dex: int | None = None
    max_int: int | None = None
    corrupted: bool | None = None
    max_price: float | None = None
    sort_by: str = "price"
    sort_dir: Literal["asc", "desc"] = "asc"

    def to_json(self) -> dict[str, Any]:
        query: dict[str, Any] = {"status": {"option": self.status}}

        if self.name:
            query["name"] = self.name
        if self.type:
            query["type"] = self.type

        # Always present, even when empty: the site sends it and omitting it makes
        # saved-query round-trips differ.
        query["stats"] = [
            {
                "type": self.stat_group,
                "filters": [s.to_json() for s in self.stats],
            }
        ]

        groups: dict[str, dict[str, Any]] = {}

        type_filters: dict[str, Any] = {}
        if self.category:
            type_filters["category"] = {"option": self.category}
        if self.rarity:
            type_filters["rarity"] = {"option": self.rarity}
        if self.min_ilvl is not None or self.max_ilvl is not None:
            type_filters["ilvl"] = _bounds(self.min_ilvl, self.max_ilvl)
        if type_filters:
            groups["type_filters"] = {"filters": type_filters}

        req_filters: dict[str, Any] = {}
        if self.max_level is not None:
            req_filters["lvl"] = _bounds(None, self.max_level)
        for key, value in (("str", self.max_str), ("dex", self.max_dex), ("int", self.max_int)):
            if value is not None:
                req_filters[key] = _bounds(None, value)
        if req_filters:
            groups["req_filters"] = {"filters": req_filters}

        if self.corrupted is not None:
            groups["misc_filters"] = {"filters": {"corrupted": {"option": self.corrupted}}}

        if self.max_price is not None:
            groups["trade_filters"] = {"filters": {"price": _bounds(None, self.max_price)}}

        if groups:
            query["filters"] = groups

        return {"query": query, "sort": {self.sort_by: self.sort_dir}}


def _bounds(minimum: float | None, maximum: float | None) -> dict[str, float]:
    out: dict[str, float] = {}
    if minimum is not None:
        out["min"] = minimum
    if maximum is not None:
        out["max"] = maximum
    return out
