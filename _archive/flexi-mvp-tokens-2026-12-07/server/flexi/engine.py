"""Pricing engine: turns a rate card (list price + provider cost per feature)
into token rates, spread tiers and the every-to-every exchange matrix.

Pricing rules, in order:
1. Value rate: what one unit is worth in anchor units (local minutes), by list
   price. This keeps the anchor true: 1 local minute = 1 token.
2. Margin guard: if fulfilling a feature at its value rate would cost the
   provider more than MAX_COST_PER_TOKEN per token, the rate is raised until
   it does not. Every token, whatever it is spent on, has a capped cost.
3. Spread: "sell" is what a member is credited for giving a unit up; "buy" is
   what a unit costs. Cheap-to-serve features have no spread (free swaps);
   costly ones carry a fee. The fee steers demand towards high-margin features.
"""
from __future__ import annotations

import copy
import math
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional

from . import config


def ceil_safe(x: float) -> int:
    """Ceil that ignores float noise (0.3/0.06 must give 5, not 6)."""
    return math.ceil(round(x, 9))


def round_half_up(x: float) -> int:
    return int(math.floor(round(x, 9) + 0.5))


@dataclass(frozen=True)
class Rate:
    feature_id: str
    sell: int              # tokens credited per unit given up (the mid rate)
    buy: int               # tokens charged per unit received (mid + spread)
    tier: str
    fee_pct: float
    value_rate: int        # rate from perceived value alone
    guard_rate: int        # minimum rate the margin guard allows
    guarded: bool          # True when the guard pushed the price up
    cost_per_token: float  # provider cost per token at the sell rate (SAR)
    vs_anchor: float       # 1 unit equals this many anchor units

    def to_dict(self) -> dict:
        return asdict(self)


class RateCardError(ValueError):
    pass


class RateCard:
    def __init__(self, features: List[dict], max_cost_per_token: float,
                 tiers: Optional[List[dict]] = None, anchor: str = config.ANCHOR_FEATURE):
        if max_cost_per_token <= 0:
            raise RateCardError("max_cost_per_token must be positive")
        self.features: Dict[str, dict] = {f["id"]: dict(f) for f in features}
        self.order: List[str] = [f["id"] for f in features]
        self.max_cost_per_token = float(max_cost_per_token)
        self.tiers = tiers or config.TIERS
        self.anchor = anchor
        if anchor not in self.features:
            raise RateCardError("anchor feature missing from rate card")
        for f in self.features.values():
            if f["list_price"] <= 0 or f["cost"] < 0:
                raise RateCardError("invalid price for %s" % f["id"])
        self.face_value = self.features[anchor]["list_price"]
        if self.features[anchor]["cost"] > self.max_cost_per_token:
            raise RateCardError("margin guard is below the anchor's own cost")
        self._rates = {fid: self._compute(fid) for fid in self.order}

    @classmethod
    def default(cls) -> "RateCard":
        return cls(copy.deepcopy(config.FEATURES), config.MAX_COST_PER_TOKEN_SAR)

    # -- pricing -----------------------------------------------------------
    def _tier_for(self, cpt: float) -> dict:
        for tier in self.tiers:
            if tier["max_cpt"] is None or round(cpt, 9) <= tier["max_cpt"]:
                return tier
        return self.tiers[-1]

    def _compute(self, fid: str) -> Rate:
        f = self.features[fid]
        value_rate = max(1, round_half_up(f["list_price"] / self.face_value))
        guard_rate = ceil_safe(f["cost"] / self.max_cost_per_token) if f["cost"] > 0 else 0
        sell = max(value_rate, guard_rate)
        cpt = f["cost"] / sell
        tier = self._tier_for(cpt)
        buy = ceil_safe(sell * (1 + tier["fee_pct"]))
        return Rate(
            feature_id=fid, sell=sell, buy=buy, tier=tier["id"], fee_pct=tier["fee_pct"],
            value_rate=value_rate, guard_rate=guard_rate, guarded=guard_rate > value_rate,
            cost_per_token=round(cpt, 4), vs_anchor=float(sell),  # anchor is always 1 token
        )

    def rate(self, fid: str) -> Rate:
        try:
            return self._rates[fid]
        except KeyError:
            raise RateCardError("unknown feature: %s" % fid)

    def feature(self, fid: str) -> dict:
        self.rate(fid)
        return self.features[fid]

    def has(self, fid: str) -> bool:
        return fid in self.features

    def tier_info(self, tier_id: str) -> dict:
        return next(t for t in self.tiers if t["id"] == tier_id)

    # -- the "diff between every feature" ------------------------------------
    def matrix(self) -> dict:
        """For every ordered pair (a, b): how much b one unit of a is worth.

        mid:        sell_a / sell_b  (official exchange rate)
        effective:  sell_a / buy_b   (what a member really gets when swapping)
        token_diff: sell_b - sell_a  (price gap in tokens per unit)
        """
        rows = {}
        for a in self.order:
            ra = self._rates[a]
            row = {}
            for b in self.order:
                rb = self._rates[b]
                row[b] = {
                    "mid": round(ra.sell / rb.sell, 6),
                    "effective": round(ra.sell / rb.buy, 6),
                    "token_diff": rb.sell - ra.sell,
                }
            rows[a] = row
        return {"order": list(self.order), "anchor": self.anchor, "rows": rows}

    def max_restricted_cpt(self) -> float:
        """Worst cost per token for bonus/gift tokens (they skip costly tiers)."""
        allowed = config.POLICY["restricted_tiers_allowed"]
        caps = [t["max_cpt"] for t in self.tiers if t["id"] in allowed and t["max_cpt"] is not None]
        return max(caps) if caps else self.max_cost_per_token

    def to_dict(self) -> dict:
        features = []
        for fid in self.order:
            f = dict(self.features[fid])
            f["rate"] = self._rates[fid].to_dict()
            features.append(f)
        return {
            "anchor": self.anchor,
            "face_value_sar": self.face_value,
            "max_cost_per_token_sar": self.max_cost_per_token,
            "min_margin_per_paid_token": round(1 - self.max_cost_per_token / self.face_value, 4),
            "tiers": self.tiers,
            "features": features,
        }

    def plan_tokens(self, allowances: Dict[str, float]) -> int:
        return int(sum(units * self._rates[fid].sell for fid, units in allowances.items()))
