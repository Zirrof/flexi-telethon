"""Demo personas. Dates are relative to 'now' so the demo never goes stale.

  reem   - student, new customer: builds her first plan from her 3-month
           history, then (after the "two weeks later" jump) runs low on data
           and tops up. The main stage story.
  khaled - heavy caller (local and international); on day 18 his international
           minutes are about to run out. Has an invoice history. Shown by name only.
  fahad  - light user (WhatsApp and calls): a small plan, mid-cycle.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import config, conversion
from .pricing import RESOURCES

MONTHS = ["سبتمبر", "أكتوبر", "نوفمبر"]

PERSONAS = [
    {
        "id": "reem", "name": "ريم", "tagline": "طالبة، أول مرة تبني باقتها", "phone": "05X XXX 4821",
        "profile": {
            "color": "#FBE7B5",
            "history": [
                {"data_gb": 17.0, "local_min": 150, "intl_min": 0},
                {"data_gb": 19.5, "local_min": 180, "intl_min": 0},
                {"data_gb": 20.5, "local_min": 170, "intl_min": 0},
            ],
            # Exam season: she streams lectures, so this cycle runs hotter than her history.
            "pace": {"data_gb": 0.85, "local_min": 7, "intl_min": 0},
        },
        "plan": None,
    },
    {
        "id": "khaled", "name": "خالد", "tagline": "", "phone": "05X XXX 1907",
        "profile": {
            "color": "#DDEFE3",
            "history": [
                {"data_gb": 9.0, "local_min": 520, "intl_min": 180},
                {"data_gb": 8.5, "local_min": 560, "intl_min": 200},
                {"data_gb": 10.0, "local_min": 540, "intl_min": 210},
            ],
            "pace": {"data_gb": 0.3, "local_min": 20, "intl_min": 8},
        },
        "plan": {"spec": {"data_gb": 10, "local_min": 600, "intl_min": 150},
                 "cycle_no": 3, "day": 18, "past_topups": [{"cycle": 2, "day": 22, "spec": {"intl_min": 50}}]},
    },
    {
        "id": "fahad", "name": "فهد", "tagline": "واتساب ومكالمات بس", "phone": "05X XXX 6310",
        "profile": {
            "color": "#F6DCD6",
            "history": [
                {"data_gb": 2.1, "local_min": 110, "intl_min": 0},
                {"data_gb": 2.4, "local_min": 130, "intl_min": 0},
                {"data_gb": 2.0, "local_min": 120, "intl_min": 0},
            ],
            "pace": {"data_gb": 0.08, "local_min": 4.5, "intl_min": 0},
        },
        "plan": {"spec": {"data_gb": 3, "local_min": 150, "intl_min": 0},
                 "cycle_no": 1, "day": 9, "past_topups": []},
    },
]


def seed(svc) -> None:
    store = svc.store
    now = svc.clock().replace(microsecond=0)  # offset is 0 after a wipe
    today = now.date()
    card = svc.card()
    days = config.CYCLE_DAYS
    for i, p in enumerate(svc.personas):
        profile = dict(p["profile"], history=[dict(h, month=MONTHS[k]) for k, h in enumerate(p["profile"]["history"])])
        member = {"id": p["id"], "name": p["name"], "tagline": p["tagline"], "phone": p["phone"],
                  "profile": profile, "sort": i}
        store.insert_member(member)
        plan = p["plan"]
        if not plan:
            continue
        q = card.price_plan(plan["spec"])
        elapsed = plan["day"] - 1
        current_start = today - timedelta(days=elapsed)
        first_start = current_start - timedelta(days=days * (plan["cycle_no"] - 1))
        at = lambda d: datetime.combine(d, now.time()) - timedelta(hours=3)  # noqa: E731
        # invoice history: subscription, then a renewal per cycle, with past top-ups in between
        for c in range(1, plan["cycle_no"] + 1):
            start = first_start + timedelta(days=days * (c - 1))
            svc._issue(member, "subscription" if c == 1 else "renewal", q, c, at(start), svc._period(start, days))
            for t in plan["past_topups"]:
                if t["cycle"] == c:
                    tq = card.price_topup(t["spec"])
                    svc._issue(member, "topup", tq, c, at(start + timedelta(days=t["day"] - 1)),
                               svc._period(start, days))
        pace = profile["pace"]
        used = {}
        for r in RESOURCES:
            inc = plan["spec"][r]
            used[r] = round(min(pace[r] * elapsed, inc), 3)
        store.put_subscription({
            "member_id": p["id"], "spec": q["spec"], "next_spec": None, "cycle_no": plan["cycle_no"],
            "cycle_start": current_start.isoformat(), "cycle_days": days, "used": used,
            "added": {r: 0 for r in RESOURCES}, "started_at": at(first_start).isoformat(),
            "conversion_tariff": conversion.TARIFF["version"],
        })
    store.put_setting("clock_offset_days", 0)
