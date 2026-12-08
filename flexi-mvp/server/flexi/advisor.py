"""Smart sizing and nudges. Rules, not a trained model: every suggestion
carries the numbers behind it, so it can be explained on stage and audited.

1. Size a new plan from the last 3 months of usage (+10% buffer).
2. Mid-cycle: project each allowance to the renewal date and suggest a
   top-up before it runs out.
3. Next cycle: if the member keeps topping up, suggest a bigger plan (it is
   cheaper than top-ups); if they leave a lot unused, suggest a smaller one.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Dict, List, Optional

from . import config, demo_plan
from .conversion import fraction
from .pricing import CARD_KEY, RESOURCES, UNL, RateCard, days_ar, qty_text

NAMES = {"data_gb": "بياناتك", "local_min": "دقائقك المحلية", "intl_min": "دقائقك الدولية"}


def ceil_step(x: float, step: int) -> int:
    return int(math.ceil(round(x, 6) / step) * step)


def clamp_qty(card: RateCard, res: str, x: float) -> int:
    spec = card[CARD_KEY[res]]
    v = max(spec["min"], ceil_step(x, spec["step"])) if x > 0 else spec["min"]
    return min(v, spec["max"])


# -- 1. new plan from history -------------------------------------------------------

def size_from_history(card: RateCard, history: List[dict]) -> dict:
    buf = 1 + config.POLICY["sizing_buffer"]
    spec, reasons, averages = {}, [], {}
    for res in RESOURCES:
        avg = sum(m[res] for m in history) / len(history)
        averages[res] = round(avg, 1)
        spec[res] = clamp_qty(card, res, avg * buf) if avg > 0 else card[CARD_KEY[res]]["min"]
    reasons.append("متوسط بياناتك آخر 3 أشهر %s جيجا، أضفنا 10%% احتياط" % fmt(averages["data_gb"]))
    if averages["local_min"]:
        reasons.append("متوسط مكالماتك المحلية %s دقيقة" % fmt(averages["local_min"]))
    if averages["intl_min"]:
        reasons.append("متوسط مكالماتك الدولية %s دقيقة" % fmt(averages["intl_min"]))
    return {"spec": spec, "reasons": reasons, "averages": averages}


def fmt(x: float) -> str:
    return ("%.1f" % x).rstrip("0").rstrip(".")


def money(x: float) -> str:
    """12.5 -> '12.50', 16.25 -> '16.25', 7 -> '7'"""
    return "%d" % x if float(x).is_integer() else "%.2f" % x


# -- 2. projection ----------------------------------------------------------------------

def cycle_position(sub: dict, today: date) -> dict:
    start = date.fromisoformat(sub["cycle_start"])
    total = sub["cycle_days"]
    elapsed = min(max((today - start).days, 0), total)
    return {"day": min(elapsed + 1, total), "elapsed": elapsed, "days_total": total,
            "days_left": total - elapsed}


def project(sub: dict, today: date, adjustments=None) -> Dict[str, dict]:
    pos = cycle_position(sub, today)
    out = {}
    for res in RESOURCES:
        inc = sub["spec"][res]
        used = float(fraction(sub["used"].get(res, 0)))
        added = sub["added"].get(res, 0)
        unlimited_in_plan = demo_plan.unlimited(sub["spec"], res)
        if added == UNL or unlimited_in_plan:
            out[res] = {"unlimited": True, "included": UNL if unlimited_in_plan else inc, "added": added, "available": None,
                        "used": round(used, 2), "remaining": None, "daily": None,
                        "projected": None, "shortfall": 0, "runs_out_in": None}
            continue
        added = int(added)
        available = inc + added + (float(adjustments.get(res, 0)) if adjustments else 0)
        remaining = max(0.0, available - used)
        daily = used / pos["elapsed"] if pos["elapsed"] else 0.0
        projected = used + daily * pos["days_left"]
        shortfall = max(0.0, projected - available)
        runs_out_in = math.floor(remaining / daily) if daily > 0 else None
        out[res] = {
            "unlimited": False, "included": inc, "added": added, "available": available,
            "used": round(used, 2), "remaining": round(remaining, 2), "daily": round(daily, 3),
            "projected": round(projected, 2), "shortfall": round(shortfall, 2),
            "runs_out_in": runs_out_in, "usage_ratio": round(min(1.0, projected / available), 3) if available else 1.0,
        }
    return out


def topup_suggestion(card: RateCard, proj: Dict[str, dict], pos: dict) -> Optional[dict]:
    """The allowance that runs out soonest before renewal, and how much to add."""
    best = None
    for res in RESOURCES:
        p = proj[res]
        if p["unlimited"] or p["shortfall"] < 0.5 or p["daily"] is None:
            continue
        if p["included"] == 0 and p["added"] == 0:
            continue  # not in the plan: nothing to run out of
        step = card[CARD_KEY[res]]["step"]
        amount = min(ceil_step(p["shortfall"], step), card["topup_max"][CARD_KEY[res]])
        urgency = (p["runs_out_in"] if p["runs_out_in"] is not None else 99)
        if best is None or urgency < best["urgency"]:
            gap = pos["days_left"] - (p["runs_out_in"] or 0)
            if p["remaining"] < 1e-9:
                reason = "%s خلصت، وباقي على التجديد %s" % (NAMES[res], days_ar(pos["days_left"]))
            else:
                reason = "بمعدل استخدامك، %s تخلص بعد %s، قبل التجديد بـ%s" % (
                    NAMES[res], days_ar(p["runs_out_in"] or 0), days_ar(gap))
            best = {"resource": res, "amount": amount, "urgency": urgency, "reason": reason,
                    "spec": {r: (amount if r == res else 0) for r in RESOURCES}}
    if not best:
        return None
    q = card.price_topup(best["spec"])
    best["quote_total"] = q["total"]
    best["headline"] = "%s بتخلص قبل التجديد" % {"data_gb": "بياناتك", "local_min": "دقائقك المحلية",
                                                 "intl_min": "دقائقك الدولية"}[best["resource"]]
    best["body"] = "اشحن %s بـ %s ر.س شامل الرسوم" % (qty_text(best["resource"], best["amount"]), money(q["total"]))
    del best["urgency"]
    return best


# -- 3. next cycle ------------------------------------------------------------------------

def resize_suggestion(card: RateCard, sub: dict, proj: Dict[str, dict], pos: dict,
                      topup_paid: float) -> Optional[dict]:
    if pos["elapsed"] < 7:
        return None  # too early to judge
    current = sub["spec"]
    base = sub.get("next_spec") or current
    nxt = dict(base)
    changes = []
    grew = False
    for res in RESOURCES:
        p = proj[res]
        if p["unlimited"] or p["daily"] is None:
            continue
        inc = current[res]
        if p["added"] > 0 or p["shortfall"] >= 0.5:
            want = clamp_qty(card, res, p["projected"])
            if want > base[res]:
                nxt[res] = want
                changes.append(res)
                grew = True
        elif inc and p["usage_ratio"] < config.POLICY["downsize_below"]:
            want = clamp_qty(card, res, p["projected"] * (1 + config.POLICY["sizing_buffer"]))
            if want < base[res]:
                nxt[res] = want
                changes.append(res)
    if not changes or nxt == base:
        return None
    now_price = demo_plan.quote(card, current)["total"]
    new_price = demo_plan.quote(card, nxt)["total"]
    diff = round(new_price - now_price, 2)
    what = "، ".join("%s %s" % ({"data_gb": "البيانات", "local_min": "الدقائق المحلية",
                                   "intl_min": "الدقائق الدولية"}[r], qty_text(r, nxt[r])) for r in changes)
    if grew:
        headline = "خلّ باقتك الجاية على قدّ استخدامك"
        body = "%s من الدورة الجاية بـ %s ر.س زيادة بس" % (what, money(diff))
        reasons = []
        if topup_paid:
            reasons.append("دفعت %s ر.س على الشحن هالدورة" % money(topup_paid))
        reasons.append("متوقع تستخدم %s قبل التجديد" % "، ".join(
            qty_text(r, ceil_step(proj[r]["projected"], 1)) for r in changes))
    else:
        headline = "تقدر توفّر الدورة الجاية"
        body = "%s ووفّر %s ر.س" % (what, money(-diff))
        reasons = ["متوقع تستخدم %s من %s" % (
            qty_text(r, ceil_step(proj[r]["projected"], 1)), qty_text(r, current[r])) for r in changes]
    return {"kind": "grow" if grew else "shrink", "spec": nxt, "headline": headline, "body": body,
            "reasons": reasons, "price_now": now_price, "price_next": new_price, "diff": diff,
            "topup_paid": round(topup_paid, 2)}
