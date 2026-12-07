"""KSA market benchmark: official prepaid prices read on 7 Dec 2026 (VAT
included, 4 weeks). Single source of truth for research/pricing_fit.py and
for the "cheaper than the market?" figures in the app and console.

Sources: stc.com.sa prepaid page, shop.sa.zain.com Build Your Own Plan,
virginmobile.sa/join (Baqah + Custom), mobily.com.sa prepaid page.
"""
from __future__ import annotations

import statistics as st
from typing import List, Optional

from .pricing import APP_IDS, UNL, RateCard

INF = 10 ** 6  # "unlimited" inside comparisons

# (operator, plan, GB, local minutes, price SAR, social)
_FIXED = [
    ("stc", "سوا بيسك", 1, 100, 34.50, "1 جيجا"),
    ("stc", "سوا لايك بلس", 20, 600, 86.25, "20 جيجا"),
    ("stc", "سوا كابتن", 30, 630, 97.75, "واتساب وخرائط"),
    ("stc", "سوا شير بلس", 40, 1540, 132.25, "55 جيجا"),
    ("stc", "سوا 120", 45, 1300, 138.00, "3 تطبيقات"),
    ("stc", "سوا 150", 70, 1180, 172.50, "غير محدود"),
    ("stc", "سوا 175", 85, 1200, 201.25, "غير محدود"),
    ("stc", "سوا ستار بلس", 127, 1450, 276.00, "غير محدود"),
    ("stc", "سوا هيرو", INF, INF, 414.00, "غير محدود"),
    ("فيرجن", "باقة 45", 3, 250, 51.75, "1 جيجا"),
    ("فيرجن", "باقة 70", 20, 350, 80.50, "20 جيجا"),
    ("فيرجن", "باقة 90", 30, 450, 103.50, "غير محدود"),
    ("فيرجن", "باقة 100", 40, 750, 115.00, "غير محدود"),
    ("فيرجن", "باقة 110", 45, 745, 126.50, "غير محدود"),
    ("فيرجن", "باقة 150", 55, INF, 172.50, "غير محدود"),
    ("فيرجن", "باقة 185", 80, INF, 212.75, "غير محدود"),
    ("فيرجن", "باقة 365", INF, INF, 419.75, "غير محدود"),
    ("موبايلي", "مسبقة الدفع 30", 1, 100, 34.50, "1 جيجا"),
]
# Zain "Build Your Own Plan": data tier (with 100 + 150 free minutes) + minutes upgrade.
_ZAIN_DATA = [(2, 49.00), (15, 80.01), (30, 104.01), (55, 139.00), (80, 184.00), (INF, 379.01)]
_ZAIN_MIN = [(250, 0.00), (500, 7.00), (1500, 15.00), (INF, 30.00)]


def _label(n: int, unit: str) -> str:
    return "غير محدود" if n >= INF else "%s %s" % ("{:,}".format(n), unit)


def fixed_plans() -> List[dict]:
    out = [{"operator": o, "name": n, "gb": g, "minutes": m, "price": p, "social": s, "builder": False}
           for o, n, g, m, p, s in _FIXED]
    for g, p in _ZAIN_DATA:
        for m, a in _ZAIN_MIN:
            out.append({"operator": "زين", "name": "ابنِ باقتك %s / %s" % (_label(g, "جيجا"), _label(m, "دقيقة")),
                        "gb": g, "minutes": m, "price": round(p + a, 2),
                        "social": "2 جيجا" if g == 2 else "غير محدود", "builder": True})
    return out


FIXED = fixed_plans()

# Cheapest official extra-data / extra-minutes options today (for the top-up comparison).
ADDONS = {
    "data_gb": {"operator": "stc", "name": "سوا يومي", "qty": 1, "price": 17.25, "validity": "يوم واحد"},
    "local_min": {"operator": "stc", "name": "إضافة 100 دقيقة", "qty": 100, "price": 23.00, "validity": "4 أسابيع"},
}

GRID_GB = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 18, 20, 22, 25, 28, 30, 33, 35, 38, 40, 45, 50, 60, 70, 80, 90, 100]
GRID_MIN = [100, 150, 200, 300, 400, 500, 600, 800, 1000, 1200, 1500]


def _need(v) -> int:
    return INF if v == UNL else int(v)


def cheapest_covering(gb, minutes, plans: Optional[List[dict]] = None) -> Optional[dict]:
    g, m = _need(gb), _need(minutes)
    ok = [p for p in (plans or FIXED) if p["gb"] >= g and p["minutes"] >= m]
    return min(ok, key=lambda p: p["price"]) if ok else None


def compare(card: RateCard, spec: dict) -> Optional[dict]:
    """The build vs the cheapest fixed plan in the market that covers it.
    Plans with international minutes have no fixed equivalent, so: None."""
    q = card.price_plan(spec)
    s = q["spec"]
    if s["intl_min"]:
        return None
    best = cheapest_covering(s["data_gb"], s["local_min"])
    if not best:
        return None
    saving = round(best["price"] - q["total"], 2)
    return {"plan": as_dict(best), "flexi_total": q["total"], "saving": saving}


def _grid_savings(card: RateCard, plans: Optional[List[dict]] = None) -> List[float]:
    """Saving (SAR) per need on the grid; fixed plans include social, so the build takes all six apps."""
    out = []
    for g in GRID_GB:
        for m in GRID_MIN:
            best = cheapest_covering(g, m, plans)
            if not best:
                continue
            total = card.price_plan({"data_gb": g, "local_min": m, "intl_min": 0, "apps": APP_IDS})["total"]
            out.append(round(best["price"] - total, 2))
    return out


def _summary(savings: List[float]) -> dict:
    return {
        "needs": len(savings),
        "cheaper_share": round(sum(1 for s in savings if s > 0) / len(savings), 3) if savings else 0,
        "median_saving": round(st.median(savings), 2) if savings else 0,
        "mean_saving": round(st.mean(savings), 2) if savings else 0,
    }


def benchmark(card: RateCard, sensitivity: bool = True) -> dict:
    """How often Flexi (plan + fee, all six apps) beats the cheapest covering fixed plan."""
    out = {"market": _summary(_grid_savings(card)), "by_operator": {}}
    for op in ("stc", "فيرجن", "زين"):
        out["by_operator"][op] = _summary(_grid_savings(card, [p for p in FIXED if p["operator"] == op]))
    if sensitivity:
        rows = []
        for fee in sorted({575, 920, 1150, 1495, card["flexi_fee"]}):
            raw = dict(card.raw, flexi_fee=fee)
            rows.append(dict(_summary(_grid_savings(RateCard(raw))), fee=round(fee / 100.0, 2),
                             current=fee == card["flexi_fee"]))
        out["fee_sensitivity"] = rows
    return out


def plans_for_display() -> List[dict]:
    rows = []
    for p in FIXED:
        if p["builder"] and p["minutes"] not in (250, INF):
            continue  # keep the table short: Zain builder at base minutes and unlimited only
        rows.append(dict(p, gb=None if p["gb"] >= INF else p["gb"],
                         minutes=None if p["minutes"] >= INF else p["minutes"]))
    return rows


def as_dict(p: Optional[dict]) -> Optional[dict]:
    if not p:
        return None
    return dict(p, gb=None if p["gb"] >= INF else p["gb"], minutes=None if p["minutes"] >= INF else p["minutes"])

