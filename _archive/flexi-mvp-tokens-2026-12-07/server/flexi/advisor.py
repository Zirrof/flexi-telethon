"""Rule-based advisor: reads real usage signals and proposes the swap that
serves the member's need while steering towards high-margin destinations.

Rules, not a trained model: every suggestion carries the signals behind it,
so it can be explained on stage and audited by the provider. An LLM can later
rephrase the copy; the numbers always come from the pricing engine.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Dict, List, Optional

from . import config
from .engine import RateCard
from .exchange import ExchangeContext, QuoteError, build_quote, max_from_units

# Subscriptions that protect the member are never offered as swap sources.
SWAPPABLE_SUBSCRIPTIONS = {"streaming"}


def days_ar(n: int) -> str:
    n = int(n)
    if n == 1:
        return "يوم"
    if n == 2:
        return "يومين"
    if 3 <= n <= 10:
        return "%d أيام" % n
    return "%d يومًا" % n


def cycle_position(member: dict, today: date) -> dict:
    start = date.fromisoformat(member["cycle_start"])
    total = member["cycle_days"]
    day = min(max((today - start).days + 1, 1), total)
    return {"day": day, "days_total": total, "days_left": total - day}


def project(card: RateCard, member: dict, allowances: Dict[str, dict], today: date) -> Dict[str, dict]:
    pos = cycle_position(member, today)
    engagement = member["signals"].get("engagement", {})
    out = {}
    for fid in card.order:
        f = card.feature(fid)
        a = allowances.get(fid, {"included": 0, "used": 0, "added": 0, "converted": 0})
        available = a["included"] + a["added"] - a["converted"]
        remaining = available - a["used"]
        if f["kind"] == "consumable":
            daily = a["used"] / pos["day"]
            more = daily * pos["days_left"]
            surplus = max(0.0, remaining - more)
            shortfall = max(0.0, more - remaining)
            projected_use = a["used"] + more
            usage_ratio = min(1.0, projected_use / available) if available > 0 else 1.0
            runs_out_in = math.floor(remaining / daily) if daily > 0 else None
        else:
            engaged = engagement.get(fid, 0) > 0 or fid not in SWAPPABLE_SUBSCRIPTIONS
            surplus = float(remaining) if (not engaged and f["kind"] == "subscription") else 0.0
            shortfall = 0.0
            projected_use = float(available) if engaged else 0.0
            usage_ratio = 1.0 if engaged else 0.0
            runs_out_in = None
        out[fid] = {
            "available": available,
            "used": a["used"],
            "remaining": round(remaining, 2),
            "projected_use": round(projected_use, 2),
            "surplus": round(surplus, 2),
            "shortfall": round(shortfall, 2),
            "usage_ratio": round(usage_ratio, 3),
            "confidence_unused": round(1 - usage_ratio, 3),
            "runs_out_in_days": runs_out_in,
            "included": a["included"],
            "added": a["added"],
            "engagement": engagement.get(fid),
        }
    return out


# -- suggestions ---------------------------------------------------------------

def _needs(card: RateCard, member: dict, proj: Dict[str, dict], pos: dict) -> List[dict]:
    needs = []
    trip = member["signals"].get("trip")
    if trip and 0 <= trip["in_days"] <= 14:
        gb = math.ceil(trip["days"] * config.POLICY["roaming_gb_per_day"])
        missing = gb - math.floor(proj["roaming"]["remaining"])
        if missing > 0:
            needs.append({
                "feature": "roaming", "units": missing, "urgency": 1.0,
                "headline": "رحلتك إلى %s قريبة" % trip["city"],
                "reason": "رحلتك إلى %s بعد %s، وباقتك ما فيها تجوال" % (trip["city"], days_ar(trip["in_days"])),
            })
    for fid in ("intl_min", "local_min", "data", "social"):
        p = proj[fid]
        if p["shortfall"] >= 1:
            f = card.feature(fid)
            units = math.ceil(p["shortfall"])
            if f["unit"] == "min":
                units = int(math.ceil(units / 5.0) * 5)
            out_in = p["runs_out_in_days"]
            reason = "بمعدل استخدامك، %s تخلص بعد %s، قبل التجديد بـ%s" % (
                f["name"], days_ar(out_in or 0), days_ar(pos["days_left"] - (out_in or 0)))
            needs.append({"feature": fid, "units": units, "urgency": 0.8, "reason": reason,
                          "headline": "%s بتخلص قبل التجديد" % f["name"]})
    return needs


def _sources(card: RateCard, proj: Dict[str, dict], exclude: set) -> List[str]:
    # Never suggest giving up something the member just acquired: it would undo their own choice.
    candidates = [fid for fid, p in proj.items()
                  if fid not in exclude and p["surplus"] >= 1 and p["added"] == 0]
    # Most clearly unused first; on ties, release what costs us most per token.
    return sorted(candidates, key=lambda fid: (-proj[fid]["confidence_unused"],
                                               -card.rate(fid).cost_per_token))


def _plan(card: RateCard, ctx: ExchangeContext, proj: Dict[str, dict], src: str, dst: str,
          want: int) -> Optional[dict]:
    rs, rd = card.rate(src), card.rate(dst)
    src_max = min(math.floor(proj[src]["surplus"]), max_from_units(card, ctx, src))
    if src_max < 1:
        return None
    pool = src_max * rs.sell + ctx.spendable(rd.tier)
    units = min(want, pool // rd.buy)
    if units < 1:
        return None
    src_units = min(src_max, math.ceil(units * rd.buy / rs.sell))
    try:
        quote = build_quote(card, ctx, src, src_units, dst, units)
    except QuoteError:
        return None
    return {"quote": quote, "covers": units >= want}


def _unit_text(f: dict, n: float) -> str:
    n = int(n) if float(n).is_integer() else n
    word = f["unit_ar_pl"] if isinstance(n, int) and 3 <= n <= 10 else f["unit_ar"]
    return "%s %s" % ("{:,}".format(n), word)


def qty(f: dict, n: float) -> str:
    """'135 دقيقة محلية', '1 جيجا تجوال', 'شهر بث'."""
    if f["unit"] == "month" and n == 1:
        return "شهر %s" % f["qty_suffix"]
    return "%s %s" % (_unit_text(f, n), f["qty_suffix"])


def _swap_body(card: RateCard, q: dict) -> str:
    fs, fd = card.feature(q["from"]["feature"]), card.feature(q["to"]["feature"])
    topup = q["tokens"]["from_wallet"]
    # Customer-facing text: the wallet top-up is spoken in extra local minutes (1 token = 1 minute).
    extra = " + %s إضافية" % qty(card.feature(card.anchor), topup) if topup else ""
    return "%s%s = %s" % (qty(fs, q["from"]["units"]), extra, qty(fd, q["to"]["units"]))


def suggestions(card: RateCard, member: dict, proj: Dict[str, dict], ctx: ExchangeContext,
                today: date, churn: dict) -> List[dict]:
    pos = cycle_position(member, today)
    out: List[dict] = []
    needs = _needs(card, member, proj, pos)
    used_sources: set = {n["feature"] for n in needs}
    trip = member["signals"].get("trip")
    if trip and 0 <= trip["in_days"] <= 14:
        used_sources.add("roaming")  # keep roaming for the trip even once it is covered
    for need in needs:
        best = None
        for src in _sources(card, proj, exclude=used_sources):
            plan = _plan(card, ctx, proj, src, need["feature"], need["units"])
            if plan and (best is None or (plan["covers"] and not best["covers"])):
                best = plan
                if plan["covers"]:
                    break
        if not best:
            continue
        q = best["quote"]
        src = q["from"]["feature"]
        used_sources.add(src)
        reasons = [need["reason"], _surplus_reason(card, src, proj[src])]
        if not best["covers"]:
            reasons.append("يغطي %s من %s تحتاجها" % (q["to"]["units"], need["units"]))
        out.append({
            "id": "need-%s" % need["feature"], "kind": "need", "priority": need["urgency"],
            "headline": need["headline"], "body": _swap_body(card, q), "reasons": reasons,
            "action": _action(q), "quote": q,
        })

    boost = _boost(card, member, proj, ctx, exclude=used_sources)
    if boost:
        out.append(boost)
    if churn["level"] != "low":
        out.append({
            "id": "retention", "kind": "retention", "priority": 0.9,
            "headline": "هدية ولاء: %d توكن" % churn["gift_tokens"],
            "body": "تُصرف على البيانات والبث والدعم والقسائم، وتنتهي بعد 30 يومًا.",
            "reasons": [d["label"] for d in churn["drivers"]],
            "action": {"type": "gift", "tokens": churn["gift_tokens"]},
            "provider_only": True,
        })
    return out[:3]


def _surplus_reason(card: RateCard, fid: str, p: dict) -> str:
    f = card.feature(fid)
    if f["kind"] == "subscription":
        return "ما استخدمت %s هذا الشهر" % f["name"]
    return "متوقع يبقى عندك %s بدون استخدام" % qty(f, math.floor(p["surplus"]))


def _boost(card: RateCard, member: dict, proj: Dict[str, dict], ctx: ExchangeContext,
           exclude: set) -> Optional[dict]:
    """Turn a clearly unused, costly allowance into a cheap-to-serve perk."""
    sources = [s for s in _sources(card, proj, exclude) if proj[s]["confidence_unused"] >= 0.8]
    if not sources:
        return None
    src = sources[0]
    rs = card.rate(src)
    dst = "voucher"
    rd = card.rate(dst)
    if src == dst or rd.tier != "green":
        return None
    budget = min(int(proj[src]["surplus"] * rs.sell * 0.4), ctx.cap_remaining, 400)
    units = budget // rd.buy
    if units < 1:
        return None
    src_units = math.ceil(units * rd.buy / rs.sell)
    try:
        q = build_quote(card, ctx, src, src_units, dst, units)
    except QuoteError:
        return None
    fd = card.feature(dst)
    return {
        "id": "boost-%s" % src, "kind": "boost", "priority": 0.5,
        "headline": "لا تخلي %s تروح عليك" % card.feature(src)["name"],
        "body": "%s = %s بقيمة %d ر.س، والتبديل مجاني" % (
            qty(card.feature(src), src_units), _unit_text(fd, units), units * fd["list_price"]),
        "reasons": [_surplus_reason(card, src, proj[src]), "التبديل إلى القسائم بدون رسوم"],
        "action": _action(q), "quote": q,
    }


def _action(q: dict) -> dict:
    return {"type": "exchange", "from": q["from"]["feature"], "amount": q["from"]["units"],
            "to": q["to"]["feature"], "to_units": q["to"]["units"]}


# -- churn risk and value statement -----------------------------------------------

def consumed_value(card: RateCard, proj: Dict[str, dict]) -> Dict[str, float]:
    """List value of what the member is on track to use from the plan itself."""
    values = {}
    for fid, p in proj.items():
        cap = max(0.0, p["included"])
        values[fid] = round(min(p["projected_use"], cap) * card.feature(fid)["list_price"], 2)
    return values


def churn_risk(card: RateCard, member: dict, plan: dict, proj: Dict[str, dict]) -> dict:
    s = member["signals"]
    value = sum(consumed_value(card, proj).values())
    ratio = value / plan["fee_sar"]
    drivers = []
    score = 0.0
    part = max(0.0, min(1.0, (1.0 - ratio) / 0.8)) * 40
    if part >= 5:
        drivers.append({"label": "يستفيد بقيمة %d ر.س فقط مقابل %d ر.س" % (value, plan["fee_sar"]), "points": round(part)})
    score += part
    trend = s.get("usage_trend", 0)
    part = max(0.0, min(1.0, -trend)) * 20
    if part >= 3:
        drivers.append({"label": "استخدامه نزل %d%% عن آخر 3 أشهر" % round(-trend * 100), "points": round(part)})
    score += part
    visits = s.get("cancel_page_visits", 0)
    part = min(visits, 3) / 3 * 25
    if part:
        drivers.append({"label": "زار صفحة إلغاء الاشتراك %s" % ("مرة" if visits == 1 else "مرتين" if visits == 2 else "%d مرات" % visits), "points": round(part)})
    score += part
    days = s.get("contract_days_left", 365)
    part = max(0.0, 1 - days / 30) * 15
    if part:
        drivers.append({"label": "عقده ينتهي بعد %s" % days_ar(days), "points": round(part)})
    score += part
    score = round(score)
    level = "high" if score >= 60 else "medium" if score >= 35 else "low"
    gift = config.POLICY["retention_gift_tokens"][level]
    return {
        "score": score, "level": level, "value_ratio": round(ratio, 2),
        "drivers": sorted(drivers, key=lambda d: -d["points"]),
        "gift_tokens": gift,
        "gift_max_cost_sar": round(gift * card.max_restricted_cpt(), 2),
    }


def value_statement(card: RateCard, plan: dict, proj: Dict[str, dict], cycle_tx: List[dict]) -> dict:
    consumed = consumed_value(card, proj)
    purchases = sum(t["detail"].get("price_sar", 0) for t in cycle_tx if t["kind"] == "purchase")
    gained = 0.0
    for t in cycle_tx:
        if t["kind"] in ("swap", "spend"):
            to = t["detail"]["to"]
            gained += to["units"] * card.feature(to["feature"])["list_price"]
    paid = plan["fee_sar"] + purchases
    used = sum(consumed.values())
    total = used + gained
    breakdown = [
        {"feature": fid, "value_sar": v} for fid, v in consumed.items() if v > 0
    ]
    breakdown.sort(key=lambda b: -b["value_sar"])
    plan_list = sum(units * card.feature(fid)["list_price"] for fid, units in plan["allowances"].items())
    return {
        "paid_sar": round(paid, 2),
        "fee_sar": plan["fee_sar"],
        "purchases_sar": round(purchases, 2),
        "used_value_sar": round(used, 2),
        "gained_value_sar": round(gained, 2),
        "total_value_sar": round(total, 2),
        "multiple": round(total / paid, 2) if paid else None,
        "plan_list_value_sar": round(plan_list, 2),
        "breakdown": breakdown,
    }
