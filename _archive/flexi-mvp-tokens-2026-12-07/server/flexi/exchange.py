"""Exchange quotes: every move between features goes through tokens.

    feature -> tokens   "convert"  (give up allowance, get tokens)
    tokens  -> feature  "spend"    (pay tokens, get allowance)
    feature -> feature  "swap"     (both in one step; wallet tops up any gap,
                                    any surplus lands in the wallet)

This module is pure: it reads a context snapshot and returns a quote dict.
Applying a quote to storage is the service layer's job.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Optional

from .engine import RateCard

TOKENS = "tokens"


class QuoteError(Exception):
    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


@dataclass
class ExchangeContext:
    remaining: Callable[[str], float]   # allowance left for a feature this cycle
    spendable: Callable[[str], int]     # wallet tokens usable for a destination tier
    cap_remaining: int                  # tokens still convertible this cycle


def max_from_units(card: RateCard, ctx: ExchangeContext, fid: str) -> int:
    """Largest whole amount of a feature that can be converted right now."""
    rate = card.rate(fid)
    by_allowance = math.floor(round(ctx.remaining(fid), 6))
    by_cap = ctx.cap_remaining // rate.sell
    return max(0, min(by_allowance, by_cap))


def build_quote(card: RateCard, ctx: ExchangeContext, from_id: str, amount: Optional[int],
                to_id: str, to_units: Optional[int] = None) -> dict:
    if from_id == to_id:
        raise QuoteError("same_feature", "اختر ميزة مختلفة للتبديل")
    for fid in (from_id, to_id):
        if fid != TOKENS and not card.has(fid):
            raise QuoteError("unknown_feature", "ميزة غير معروفة", feature=fid)

    # ---- source side ------------------------------------------------------
    if from_id == TOKENS:
        kind = "spend"
        n = 0
        tokens_from_source = 0
        if to_units is None:
            raise QuoteError("invalid_amount", "حدد الكمية المطلوبة")
    else:
        src = card.rate(from_id)
        n = _positive_int(amount, "حدد كمية صحيحة للتبديل")
        available = math.floor(round(ctx.remaining(from_id), 6))
        if n > available:
            raise QuoteError("insufficient_allowance", "رصيدك من هذه الميزة لا يكفي",
                             available=available)
        tokens_from_source = n * src.sell
        if tokens_from_source > ctx.cap_remaining:
            raise QuoteError("cap_exceeded", "تجاوزت حد التبديل الشهري",
                             cap_remaining=ctx.cap_remaining,
                             max_units=ctx.cap_remaining // src.sell)
        kind = "convert" if to_id == TOKENS else "swap"

    # ---- destination side ---------------------------------------------------
    if to_id == TOKENS:
        m, need, spread, tier = 0, 0, 0, None
        wallet_topup = 0
        to_wallet = tokens_from_source
    else:
        dst = card.rate(to_id)
        tier = dst.tier
        if to_units is None:
            m = tokens_from_source // dst.buy or 1
        else:
            m = _positive_int(to_units, "حدد كمية صحيحة")
        need = m * dst.buy
        wallet_topup = max(0, need - tokens_from_source)
        to_wallet = max(0, tokens_from_source - need)
        eligible = ctx.spendable(tier)
        if wallet_topup > eligible:
            raise QuoteError("insufficient_tokens", "رصيد التوكن لا يكفي",
                             needed=wallet_topup, available=eligible)
        spread = m * (dst.buy - dst.sell)

    return {
        "kind": kind,
        "from": {"feature": from_id, "units": n, "tokens": tokens_from_source},
        "to": {"feature": to_id, "units": m, "tokens": need},
        "tokens": {
            "from_source": tokens_from_source,
            "from_wallet": wallet_topup,
            "to_destination": need,
            "to_wallet": to_wallet,
            "spread": spread,
        },
        "destination_tier": tier,
        "economics": _economics(card, from_id, n, to_id, m, wallet_topup, to_wallet, need, spread),
        "limits": {
            "max_from_units": max_from_units(card, ctx, from_id) if from_id != TOKENS else 0,
            "cap_remaining": ctx.cap_remaining,
        },
    }


def _positive_int(value, message: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise QuoteError("invalid_amount", message)
    if number < 1 or number != value and float(value) != number:
        raise QuoteError("invalid_amount", message)
    return number


def _economics(card: RateCard, from_id, n, to_id, m, wallet_topup, to_wallet, need, spread) -> dict:
    """Two views of the same move: what the member perceives, what we pay."""
    face = card.face_value
    gives = wallet_topup * face
    released = 0.0
    if from_id != TOKENS:
        f = card.feature(from_id)
        gives += n * f["list_price"]
        released = n * f["cost"]
    if to_id != TOKENS:
        f = card.feature(to_id)
        gets = m * f["list_price"]
        fulfilment = m * f["cost"]
    else:
        gets = to_wallet * face
        fulfilment = 0.0
    gets_total = gets + (to_wallet * face if to_id != TOKENS else 0)
    return {
        "customer": {
            "gives_list_sar": round(gives, 2),
            "gets_list_sar": round(gets_total, 2),
            "fee_tokens": spread,
            "fee_sar": round(spread * face, 2),
        },
        "provider": {
            "fulfilment_cost_sar": round(fulfilment, 2),
            # Upper bound: only real if the member would have used the allowance.
            "released_cost_sar": round(released, 2),
            "net_cost_sar": round(fulfilment - released, 2),
            "cost_per_token_sar": round(fulfilment / need, 4) if need else 0.0,
            "perceived_to_cost": round(gets / fulfilment, 1) if fulfilment else None,
            "spread_tokens": spread,
        },
    }
