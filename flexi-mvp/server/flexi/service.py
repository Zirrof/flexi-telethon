"""Use cases. Every write runs under one lock inside one SQLite transaction,
and prices are recomputed from the live rate card at the moment of payment,
so the UI can never charge a stale price.
"""
from __future__ import annotations

import copy
import threading
from datetime import date, datetime, timedelta
from typing import Callable, Dict, List, Optional

from . import advisor, config, invoices
from .pricing import RESOURCES, UNL, PricingError, RateCard, sar
from .store import Store


class NotFound(Exception):
    pass


class BadRequest(Exception):
    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details


RES_LABEL = {
    "data_gb": {"name": "البيانات المحلية", "unit": "جيجا", "icon": "data"},
    "local_min": {"name": "الدقائق المحلية", "unit": "دقيقة", "icon": "phone"},
    "intl_min": {"name": "الدقائق الدولية", "unit": "دقيقة", "icon": "globe"},
}

# Rate card fields the operator edits from its console (SAR).
RATE_FIELDS = [
    ("line_base", "الخط الأساسي", "plan", ["line_base"]),
    ("data_t1", "بيانات: أول 10 جيجا (لكل جيجا)", "plan", ["data", "tiers", 0, "price"]),
    ("data_t2", "بيانات: بعد 10 جيجا (لكل جيجا)", "plan", ["data", "tiers", 1, "price"]),
    ("local_t1", "دقيقة محلية حتى 1000", "plan", ["local_min", "tiers", 0, "price"]),
    ("local_t2", "دقيقة محلية بعد 1000", "plan", ["local_min", "tiers", 1, "price"]),
    ("intl", "دقيقة دولية", "plan", ["intl_min", "tiers", 0, "price"]),
    ("flexi_fee", "رسوم اشتراك Flexi (لكل دورة)", "fees", ["flexi_fee"]),
    ("topup_fee", "رسوم الشحن (لكل عملية)", "fees", ["topup_fee"]),
    ("topup_data", "شحن: لكل جيجا", "topup", ["topup_unit", "data"]),
    ("topup_local", "شحن: لكل دقيقة محلية", "topup", ["topup_unit", "local_min"]),
    ("topup_intl", "شحن: لكل دقيقة دولية", "topup", ["topup_unit", "intl_min"]),
    ("topup_data_unl", "شحن: بيانات غير محدودة (سعر الدورة كاملة، يُحسب على الأيام الباقية)", "topup",
     ["topup_unit", "data_unl"]),
]


def _get(d, path):
    for p in path:
        d = d[p]
    return d


def _set(d, path, value):
    for p in path[:-1]:
        d = d[p]
    d[path[-1]] = value


class FlexiService:
    def __init__(self, db_path: str = ":memory:", clock: Optional[Callable[[], datetime]] = None):
        self.store = Store(db_path)
        self.lock = threading.RLock()
        self.clock = clock or datetime.now
        if not self.store.members():
            self.reset()

    # -- basics --------------------------------------------------------------------
    def offset_days(self) -> int:
        return int(self.store.get_setting("clock_offset_days", 0))

    def now(self) -> datetime:
        return (self.clock() + timedelta(days=self.offset_days())).replace(microsecond=0)

    def card(self) -> RateCard:
        raw = self.store.get_setting("rate_card")
        return RateCard(raw) if raw else RateCard.default()

    def _member(self, member_id: str) -> dict:
        m = self.store.member(member_id)
        if not m:
            raise NotFound("member not found")
        return m

    @staticmethod
    def _bad(e: PricingError) -> BadRequest:
        return BadRequest(e.code, e.message, **e.details)

    # -- catalog -------------------------------------------------------------------
    def catalog(self) -> dict:
        card = self.card()
        out = card.to_dict()
        out.update({
            "operator": config.OPERATOR,
            "platform_share": config.PLATFORM_SHARE,
            "resources": RES_LABEL,
            "now": self.now().isoformat(),
            "demo_day": self.offset_days(),
        })
        return out

    def members(self) -> List[dict]:
        out = []
        for m in self.store.members():
            sub = self.store.subscription(m["id"])
            out.append({"id": m["id"], "name": m["name"], "tagline": m["tagline"],
                        "status": "active" if sub else "new", "color": m["profile"].get("color")})
        return out

    # -- quotes --------------------------------------------------------------------
    def quote_plan(self, spec: dict) -> dict:
        card = self.card()
        try:
            q = card.price_plan(spec)
        except PricingError as e:
            raise self._bad(e)
        return {"quote": q, "economics": invoices.economics(q)}

    def quote_topup(self, member_id: str, spec: dict) -> dict:
        with self.lock:
            self._member(member_id)
            sub = self._require_sub(member_id)
            q = self._price_topup(sub, spec)
            return {"quote": q, "economics": invoices.economics(q)}

    def _price_topup(self, sub: dict, spec: dict) -> dict:
        pos = advisor.cycle_position(sub, self.now().date())
        try:
            return self.card().price_topup(spec, pos["days_left"], sub["cycle_days"],
                                           data_unl_active=sub["added"].get("data_gb") == UNL)
        except PricingError as e:
            raise self._bad(e)

    # -- account -------------------------------------------------------------------
    def account(self, member_id: str) -> dict:
        with self.lock:
            m = self._member(member_id)
            card = self.card()
            sub = self.store.subscription(member_id)
            today = self.now().date()
            invs = self.store.invoices(member_id)
            out = {
                "member": {"id": m["id"], "name": m["name"], "tagline": m["tagline"], "phone": m["phone"],
                           "history": m["profile"]["history"], "color": m["profile"].get("color")},
                "status": "active" if sub else "new",
                "invoices": [self._inv_summary(i) for i in invs],
                "now": self.now().isoformat(),
            }
            sizing = advisor.size_from_history(card, m["profile"]["history"])
            sizing["quote"] = card.price_plan(sizing["spec"])
            out["sizing"] = sizing
            if not sub:
                return out
            pos = advisor.cycle_position(sub, today)
            proj = advisor.project(sub, today)
            cycle_invs = [i for i in invs if i["cycle_no"] == sub["cycle_no"]]
            topup_paid = round(sum(i["total"] for i in cycle_invs if i["kind"] == "topup"), 2)
            plan_paid = round(sum(i["total"] for i in cycle_invs if i["kind"] != "topup"), 2)
            start = date.fromisoformat(sub["cycle_start"])
            out["subscription"] = {
                "spec": sub["spec"],
                "quote": card.price_plan(sub["spec"]),
                "next_spec": sub.get("next_spec"),
                "next_quote": card.price_plan(sub["next_spec"]) if sub.get("next_spec") else None,
                "cycle": dict(pos, no=sub["cycle_no"], start=sub["cycle_start"],
                              renews_on=(start + timedelta(days=sub["cycle_days"])).isoformat()),
                "resources": [dict(proj[r], id=r, **RES_LABEL[r]) for r in RESOURCES],
                "spend": {"plan": plan_paid, "topups": topup_paid, "total": round(plan_paid + topup_paid, 2)},
                "unl_topup": {"active": sub["added"].get("data_gb") == UNL,
                              "price": sar(card.unl_data_price(pos["days_left"], sub["cycle_days"])),
                              "days_left": pos["days_left"]},
            }
            out["suggestions"] = {
                "topup": advisor.topup_suggestion(card, proj, pos),
                "resize": advisor.resize_suggestion(card, sub, proj, pos, topup_paid),
            }
            return out

    @staticmethod
    def _inv_summary(i: dict) -> dict:
        return {k: i[k] for k in ("number", "kind", "kind_label", "issued_at", "total", "cycle_no")}

    def _require_sub(self, member_id: str) -> dict:
        sub = self.store.subscription(member_id)
        if not sub:
            raise BadRequest("no_plan", "ما عندك باقة فعّالة. ابنِ باقتك أول")
        return sub

    # -- writes --------------------------------------------------------------------
    def _issue(self, member: dict, kind: str, quote: dict, cycle_no: int, when: datetime,
               period: Optional[dict] = None) -> dict:
        n = self.store.next_invoice_id()
        number = "WM-%d-%06d" % (when.year, 1000 + n)
        inv = invoices.build(number, kind, member, quote, when, cycle_no, period)
        self.store.add_invoice(inv, member["id"])
        return inv

    @staticmethod
    def _period(start: date, days: int) -> dict:
        return {"from": start.isoformat(), "to": (start + timedelta(days=days - 1)).isoformat()}

    def subscribe(self, member_id: str, spec: dict) -> dict:
        with self.lock:
            m = self._member(member_id)
            if self.store.subscription(member_id):
                raise BadRequest("already_subscribed", "عندك باقة فعّالة. عدّل باقة الدورة الجاية بدلها")
            card = self.card()
            try:
                q = card.price_plan(spec)
            except PricingError as e:
                raise self._bad(e)
            when = self.now()
            with self.store.transaction():
                self.store.put_subscription({
                    "member_id": member_id, "spec": q["spec"], "next_spec": None, "cycle_no": 1,
                    "cycle_start": when.date().isoformat(), "cycle_days": config.CYCLE_DAYS,
                    "used": {r: 0 for r in RESOURCES}, "added": {r: 0 for r in RESOURCES},
                    "started_at": when.isoformat(),
                })
                inv = self._issue(m, "subscription", q, 1, when, self._period(when.date(), config.CYCLE_DAYS))
        return {"invoice": inv, "account": self.account(member_id)}

    def set_next_plan(self, member_id: str, spec: dict) -> dict:
        with self.lock:
            self._member(member_id)
            sub = self._require_sub(member_id)
            card = self.card()
            try:
                q = card.price_plan(spec)
            except PricingError as e:
                raise self._bad(e)
            sub["next_spec"] = None if q["spec"] == sub["spec"] else q["spec"]
            with self.store.transaction():
                self.store.put_subscription(sub)
        return {"quote": q, "account": self.account(member_id)}

    def topup(self, member_id: str, spec: dict) -> dict:
        with self.lock:
            m = self._member(member_id)
            sub = self._require_sub(member_id)
            q = self._price_topup(sub, spec)
            when = self.now()
            for r in RESOURCES:
                if q["spec"][r] == UNL:
                    sub["added"][r] = UNL
                elif q["spec"][r]:
                    sub["added"][r] = sub["added"].get(r, 0) + q["spec"][r]
            start = date.fromisoformat(sub["cycle_start"])
            with self.store.transaction():
                self.store.put_subscription(sub)
                inv = self._issue(m, "topup", q, sub["cycle_no"], when, self._period(start, sub["cycle_days"]))
        return {"invoice": inv, "account": self.account(member_id)}

    def invoices(self, member_id: Optional[str] = None) -> List[dict]:
        with self.lock:
            if member_id:
                self._member(member_id)
            return self.store.invoices(member_id)

    def invoice(self, number: str) -> dict:
        inv = self.store.invoice(number)
        if not inv:
            raise NotFound("invoice not found")
        return inv

    # -- demo clock ----------------------------------------------------------------
    def advance(self, days: int) -> dict:
        """Fast-forward the demo: everyone uses their plan at their usual pace,
        and plans that reach their renewal date renew (with a renewal invoice)."""
        if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 60:
            raise BadRequest("invalid_days", "عدد الأيام بين 1 و60")
        with self.lock:
            card = self.card()
            renewals = []
            with self.store.transaction():
                for _ in range(days):
                    for sub in self.store.subscriptions():
                        self._use_one_day(sub)
                        self.store.put_subscription(sub)
                    self.store.put_setting("clock_offset_days", self.offset_days() + 1)
                    today = self.now().date()
                    for sub in self.store.subscriptions():
                        while today >= date.fromisoformat(sub["cycle_start"]) + timedelta(days=sub["cycle_days"]):
                            renewals.append(self._renew(card, sub))
        return {"now": self.now().isoformat(), "demo_day": self.offset_days(), "renewals": renewals}

    def _use_one_day(self, sub: dict) -> None:
        pace = self._member(sub["member_id"])["profile"]["pace"]
        for r in RESOURCES:
            used = sub["used"].get(r, 0)
            more = pace.get(r, 0)
            added = sub["added"].get(r, 0)
            if added != UNL:
                more = max(0.0, min(more, sub["spec"][r] + added - used))
            sub["used"][r] = round(used + more, 3)

    def _renew(self, card: RateCard, sub: dict) -> dict:
        m = self._member(sub["member_id"])
        start = date.fromisoformat(sub["cycle_start"]) + timedelta(days=sub["cycle_days"])
        spec = sub.get("next_spec") or sub["spec"]
        q = card.price_plan(spec)
        sub.update({"spec": q["spec"], "next_spec": None, "cycle_no": sub["cycle_no"] + 1,
                    "cycle_start": start.isoformat(), "used": {r: 0 for r in RESOURCES},
                    "added": {r: 0 for r in RESOURCES}})
        self.store.put_subscription(sub)
        when = datetime.combine(start, self.now().time())
        inv = self._issue(m, "renewal", q, sub["cycle_no"], when, self._period(start, sub["cycle_days"]))
        return {"member": m["id"], "invoice": inv["number"], "total": inv["total"]}

    # -- operator ------------------------------------------------------------------
    def overview(self) -> dict:
        with self.lock:
            card = self.card()
            invs = self.store.invoices(limit=1000)
            subs = self.store.subscriptions()
            names = {m["id"]: m["name"] for m in self.store.members()}
        k = {"invoices": len(invs), "collected": 0.0, "plans": 0.0, "flexi_fees": 0.0, "topup_units": 0.0,
             "topup_fees": 0.0, "platform": 0.0, "operator": 0.0, "topups": 0, "subscribers": len(subs)}
        for i in invs:
            e = i["economics"]
            k["collected"] += e["total"]
            k["platform"] += e["platform"]
            k["operator"] += e["operator"]
            if i["kind"] == "topup":
                k["topups"] += 1
                k["topup_units"] += e["units"]
                k["topup_fees"] += e["fees"]
            else:
                k["plans"] += e["units"]
                k["flexi_fees"] += e["fees"]
        k = {key: (round(v, 2) if isinstance(v, float) else v) for key, v in k.items()}
        bills = [card.price_plan(s["spec"])["total"] for s in subs]
        return {
            "kpis": k,
            "avg_bill": round(sum(bills) / len(bills), 2) if bills else 0,
            "subscribers": [{"member": s["member_id"], "name": names.get(s["member_id"]),
                             "spec": s["spec"], "total": card.price_plan(s["spec"])["total"],
                             "cycle_no": s["cycle_no"]} for s in subs],
            "invoices": [dict(self._inv_summary(i), customer=i["customer"]["name"],
                              platform=i["economics"]["platform"])
                         for i in invs[:40]],
            "rate_fields": self.rate_fields(card),
            "unit_economics": {
                "flexi_fee": sar(card["flexi_fee"]),
                "topup_fee": sar(card["topup_fee"]),
                "platform_share": config.PLATFORM_SHARE,
                "cycles_per_year": round(364 / config.CYCLE_DAYS),
            },
        }

    @staticmethod
    def rate_fields(card: RateCard) -> List[dict]:
        return [{"key": k, "label": label, "group": g, "value": sar(_get(card.raw, path))}
                for k, label, g, path in RATE_FIELDS]

    def update_rate_card(self, body: dict) -> dict:
        values = body.get("values") if isinstance(body, dict) else None
        if not isinstance(values, dict):
            raise BadRequest("invalid_request", "values must be an object")
        raw = copy.deepcopy(self.card().raw)
        paths = {k: path for k, _, _, path in RATE_FIELDS}
        for k, v in values.items():
            if k not in paths:
                raise BadRequest("invalid_field", "حقل غير معروف: %s" % k)
            try:
                h = int(round(float(v) * 100))
            except (TypeError, ValueError):
                raise BadRequest("invalid_price", "سعر غير صالح", field=k)
            if h < 0:
                raise BadRequest("invalid_price", "السعر ما يكون سالب", field=k)
            _set(raw, paths[k], h)
        try:
            card = RateCard(raw)
        except PricingError as e:
            raise self._bad(e)
        with self.lock:
            self.store.put_setting("rate_card", card.raw)
        return self.overview()

    def reset(self) -> None:
        from .seed import seed
        with self.lock:
            with self.store.transaction():
                self.store.wipe()
                seed(self)
