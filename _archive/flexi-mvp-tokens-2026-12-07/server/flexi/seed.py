"""Demo personas. Dates are relative to 'now' so the demo never goes stale:
every member is on day 20 of a 30-day cycle.

Featured personas (the stage story):
  noura  - weekend trip to Dubai, never opened streaming  -> streaming to roaming
  khaled - calls family abroad daily, minutes running out -> local to international
  fahad  - low usage, visited the cancel page             -> perks + retention gift
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import config
from .store import Store

DAY = 20
CYCLE_DAYS = 30

MEMBERS = [
    {
        "id": "noura", "name": "نورة", "tagline": "مسافرة لدبي نهاية الأسبوع", "plan_id": "plus150",
        "featured": True,
        "used": {"local_min": 80, "intl_min": 5, "data": 18.4, "social": 6.2},
        "signals": {"engagement": {"streaming": 0}, "trip": {"city": "دبي", "in_days": 5, "days": 2},
                    "usage_trend": 0.05, "cancel_page_visits": 0, "contract_days_left": 200, "tenure_months": 26},
    },
    {
        "id": "khaled", "name": "خالد", "tagline": "يتصل بأهله في الخارج كل يوم", "plan_id": "plus150",
        "featured": True,
        "used": {"local_min": 40, "intl_min": 62, "data": 9, "social": 11},
        "signals": {"engagement": {"streaming": 6}, "usage_trend": 0.0, "cancel_page_visits": 0,
                    "contract_days_left": 300, "tenure_months": 14},
    },
    {
        "id": "fahad", "name": "فهد", "tagline": "يفكر يلغي اشتراكه", "plan_id": "max250",
        "featured": True,
        "used": {"local_min": 30, "intl_min": 0, "data": 6, "social": 2},
        "signals": {"engagement": {"streaming": 1}, "usage_trend": -0.45, "cancel_page_visits": 3,
                    "contract_days_left": 12, "tenure_months": 30},
    },
    {
        "id": "reem", "name": "ريم", "tagline": "طالبة، سوشيال طول اليوم", "plan_id": "plus150",
        "featured": False,
        "used": {"local_min": 25, "intl_min": 0, "data": 30, "social": 19},
        "signals": {"engagement": {"streaming": 14}, "usage_trend": 0.1, "cancel_page_visits": 0,
                    "contract_days_left": 150, "tenure_months": 8},
    },
    {
        "id": "abdullah", "name": "عبدالله", "tagline": "رب أسرة، يسافر كثير", "plan_id": "max250",
        "featured": False,
        "used": {"local_min": 600, "intl_min": 40, "data": 70, "social": 30},
        "signals": {"engagement": {"streaming": 22}, "usage_trend": 0.0, "cancel_page_visits": 0,
                    "contract_days_left": 220, "tenure_months": 41},
    },
    {
        "id": "muneera", "name": "منيرة", "tagline": "استخدامها ينزل من 3 أشهر", "plan_id": "plus150",
        "featured": False,
        "used": {"local_min": 60, "intl_min": 2, "data": 6, "social": 4},
        "signals": {"engagement": {"streaming": 2}, "usage_trend": -0.3, "cancel_page_visits": 2,
                    "contract_days_left": 20, "tenure_months": 19},
    },
]


def seed(store: Store, now: datetime) -> None:
    cycle_start = (now - timedelta(days=DAY - 1)).date().isoformat()
    for i, m in enumerate(MEMBERS):
        signals = dict(m["signals"], featured=m["featured"])
        store.insert_member({"id": m["id"], "name": m["name"], "tagline": m["tagline"],
                             "plan_id": m["plan_id"], "cycle_start": cycle_start,
                             "cycle_days": CYCLE_DAYS, "signals": signals, "sort": i})
        for fid, units in config.PLANS[m["plan_id"]]["allowances"].items():
            store.upsert_allowance(m["id"], fid, included=units, used=m["used"].get(fid, 0))
        for fid, used in m["used"].items():
            if fid not in config.PLANS[m["plan_id"]]["allowances"]:
                store.upsert_allowance(m["id"], fid, included=0, used=used)

    # Noura carries a little flexible credit from an earlier cycle: 50 from a past
    # swap's leftover, plus a loyalty gift of 10 that expires soon. The customer
    # app shows these as "extra local minutes", never as tokens.
    store.add_lot("noura", "conversion", 50, False, now - timedelta(days=40), now + timedelta(days=20))
    store.add_lot("noura", "gift", 10, True, now - timedelta(days=21), now + timedelta(days=9))


def history(service) -> None:
    """Earlier activity this cycle, run through the real service so the
    ledger, lots and allowances stay consistent with the engine.
    Customers swap feature for feature; nobody buys tokens in this app."""
    now = service.now()
    ago = lambda d: now - timedelta(days=d, hours=3)
    service.exchange("khaled", {"from": "local_min", "amount": 70, "to": "intl_min", "to_units": 10}, at=ago(11))
    service.exchange("reem", {"from": "intl_min", "amount": 30, "to": "social"}, at=ago(6))
    service.exchange("abdullah", {"from": "local_min", "amount": 270, "to": "roaming", "to_units": 2}, at=ago(5))
    service.gift("muneera", 50, at=ago(3))
