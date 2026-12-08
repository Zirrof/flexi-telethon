"""Use cases. Every write runs under one lock inside one SQLite transaction,
and prices are recomputed from the live rate card at the moment of payment,
so the UI can never charge a stale price.
"""
from __future__ import annotations

import copy
import threading
from datetime import date, datetime, time, timedelta
from fractions import Fraction
from typing import Callable, Dict, List, Optional
from uuid import uuid4

from . import advisor, config, conversion, demo_plan, invoices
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

CONVERSION_ERRORS = {
    "UNKNOWN_SERVICE": "اختر خدمة صالحة",
    "SOURCE_IS_INTO_ONLY": "هذي الخدمة تستقبل التحويل فقط",
    "SOURCE_NOT_ELIGIBLE": "رصيد هذي الخدمة غير قابل للتحويل",
    "MEMBERSHIP_NOT_ACTIVE": "التحويل يتطلب عضوية مدفوعة للدورة الحالية",
    "SAME_SERVICE": "اختر خدمة مختلفة للتحويل إليها",
    "SELECT_FOREIGN_COUNTRY": "اختر دولة للتحويل إليها",
    "COUNTRY_PRICE_UNAVAILABLE": "التحويل غير متاح لهذي الدولة",
    "QUANTITY_MUST_BE_POSITIVE": "أدخل كمية أكبر من صفر",
    "QUANTITY_NOT_MULTIPLE_OF_DELIVERY_STEP": "أدخل كمية توافق وحدة التحويل",
    "INSUFFICIENT_REMAINING_ALLOWANCE": "الكمية أكبر من رصيدك المتبقي",
    "BALANCE_EXPIRED_OR_INVALID_TIME": "انتهت صلاحية رصيد هذي الدورة",
    "BELOW_MINIMUM_TARGET_QUANTITY": "الكمية أقل من الحد المطلوب للتحويل",
}


def _get(d, path):
    for p in path:
        d = d[p]
    return d


def _set(d, path, value):
    for p in path[:-1]:
        d = d[p]
    d[path[-1]] = value


class FlexiService:
    def __init__(self, db_path: str = ":memory:", clock: Optional[Callable[[], datetime]] = None, *,
                 demo: bool = False, personas: Optional[list] = None):
        from .seed import PERSONAS
        self.store = Store(db_path)
        self.lock = threading.RLock()
        self.clock = clock or datetime.now
        self.demo = demo
        self.personas = personas if personas is not None else PERSONAS
        # Re-seed an empty database, or one seeded with a different cast of personas.
        if [m["id"] for m in self.store.members()] != [m["id"] for m in self.personas]:
            self.reset()
        self._migrate_fees()

    def _migrate_fees(self):
        with self.store.transaction():
            if self.store.get_setting("fee_defaults_v8"):
                return
            raw = self.store.get_setting("rate_card")
            if raw:
                for key, previous_default in (("flexi_fee", 575), ("topup_fee", 500)):
                    if raw[key] == previous_default:
                        raw[key] = config.RATE_CARD[key]
                self.store.put_setting("rate_card", raw)
            self.store.put_setting("fee_defaults_v8", True)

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
            "demo_subscription": self.demo,
        })
        if self.demo:
            out["demo_unlimited_price_h"] = config.DEMO_UNLIMITED_PRICE_H
            out["sms_price_h"] = config.SMS_PRICE_H
        return out

    def members(self) -> List[dict]:
        out = []
        for m in self.store.members():
            sub = self.store.subscription(m["id"])
            out.append({"id": m["id"], "name": m["name"], "tagline": m["tagline"],
                        "status": "active" if sub else "new", "color": m["profile"].get("color")})
        return out

    # -- quotes --------------------------------------------------------------------
    def _subscription_quote(self, spec: dict, options=None) -> dict:
        card = self.card()
        try:
            if options is None:
                return card.price_plan(spec)
            if not self.demo:
                raise BadRequest("demo_only", "خيارات التسعير المعلّق متاحة في العرض التجريبي فقط")
            normalized = card.normalize_plan(spec)
            return demo_plan.quote(card, dict(normalized, demo_options=demo_plan.validate(options)))
        except PricingError as e:
            raise self._bad(e)

    def quote_plan(self, spec: dict, demo_options=None) -> dict:
        q = self._subscription_quote(spec, demo_options)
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
            q = self.card().price_topup(
                spec, pos["days_left"], sub["cycle_days"],
                data_unl_active=sub["added"].get("data_gb") == UNL or demo_plan.unlimited(sub["spec"], "data_gb"))
            for res in ("local_min", "intl_min"):
                if q["spec"][res] and demo_plan.unlimited(sub["spec"], res):
                    raise BadRequest("invalid_topup", "هذا البند غير محدود في باقتك")
            return q
        except PricingError as e:
            raise self._bad(e)

    # -- mid-cycle conversion ------------------------------------------------------
    def _conversion_net(self, sub):
        transfers = self.store.conversions(sub["member_id"], sub["cycle_no"])
        return conversion.balances(transfers)

    @staticmethod
    def _finite_balance(sub, resource, adjustment):
        added = sub["added"].get(resource, 0)
        if added == UNL or demo_plan.unlimited(sub["spec"], resource):
            return None
        return sub["spec"][resource] + added + adjustment - conversion.fraction(sub["used"].get(resource, 0))

    def _conversion_sources(self, sub, net):
        quantities = {service: net[(service, None)] for service in ("DATA_SOCIAL", "LOCAL_SMS")
                      if (service, None) in net}
        for resource in ("data_gb", "local_min"):
            service = conversion.RESOURCE_SERVICES[resource]
            quantities[service] = self._finite_balance(sub, resource, net.get((service, None), Fraction()))
        return {service: value for service, value in quantities.items() if value is not None}

    @staticmethod
    def _cycle_expiry(sub, now):
        end = date.fromisoformat(sub["cycle_start"]) + timedelta(days=sub["cycle_days"])
        return datetime.combine(end, time.min, tzinfo=now.tzinfo)

    def conversion_options(self, member_id):
        with self.lock:
            sub = self._require_sub(member_id)
            tariff = conversion.TARIFF
            now = self.now()
            active = (sub["conversion_tariff"] == tariff["version"] and self._cycle_expiry(sub, now) > now
                      and self.store.has_cycle_payment(member_id, sub["cycle_no"]))
            sources = self._conversion_sources(sub, self._conversion_net(sub)) if active else {}
            return {
                "sources": [{"id": service, "available": conversion.allowance_units(service, amount)}
                            for service, amount in sources.items()
                            if tariff["services"][service]["can_switch_out"]
                            and conversion.allowance_units(service, amount) > 0],
                "services": {key: {"label": item["label_ar"], "unit": item["unit"],
                                    "requiresCountry": bool(item.get("requires_country")),
                                    "canSwitchIn": item["can_switch_in"]}
                             for key, item in tariff["services"].items()},
                "countries": [code for code in tariff["country_tiers"] if code != "SA"],
            }

    def _conversion_quote(self, sub, body):
        tariff = conversion.TARIFF
        now = self.now()
        source = body.get("sourceId")
        service = tariff["services"].get(source) if isinstance(source, str) else None
        if not service:
            raise BadRequest("UNKNOWN_SERVICE", CONVERSION_ERRORS["UNKNOWN_SERVICE"])
        available = (self._conversion_sources(sub, self._conversion_net(sub)).get(source)
                     if service["can_switch_out"] else None)
        # The input is in whole delivery units, so minutes can be quoted to an exact second.
        units = body.get("units")
        quantity = Fraction()
        if type(units) is int and units > 0:
            quantity = units * conversion.fraction(service["delivery_step"])
        try:
            quote = conversion.quote({
                "tariffVersion": tariff["version"], "sourceTariffVersion": sub["conversion_tariff"],
                "membershipPaidForCycle": self.store.has_cycle_payment(sub["member_id"], sub["cycle_no"]),
                "sourceOrigin": "flexi_paid" if available is not None else "ineligible",
                "sourceId": source, "targetId": body.get("targetId"), "countryCode": body.get("countryCode"),
                "sourceQuantity": conversion.exact(quantity),
                "availableQuantity": conversion.exact(available or Fraction()),
                "asOf": now.isoformat(), "sourceExpiresAt": self._cycle_expiry(sub, now).isoformat(),
            })
        except conversion.ConversionError as error:
            code = str(error)
            raise BadRequest(code, CONVERSION_ERRORS.get(code, "التحويل غير متاح لهذي الخدمة")) from error
        quote["remainingSourceQuantity"] = conversion.exact(available - quantity)
        return quote

    def quote_conversion(self, member_id, body):
        with self.lock, self.store.transaction():
            sub = self._require_sub(member_id)
            quote = self._conversion_quote(sub, body)
            quote_id = uuid4().hex
            self.store.add_conversion_quote(quote_id, member_id, sub["cycle_no"], quote)
        return {"quoteId": quote_id, "quote": quote}

    def convert(self, member_id, quote_id):
        if not isinstance(quote_id, str):
            raise BadRequest("INVALID_CONVERSION_QUOTE", "اطلب عرض تحويل جديد")
        with self.lock, self.store.transaction():
            saved = self.store.conversion_quote(quote_id, member_id)
            if not saved:
                raise BadRequest("INVALID_CONVERSION_QUOTE", "اطلب عرض تحويل جديد")
            quote = saved["data"]
            if not saved["confirmed"]:
                sub = self._require_sub(member_id)
                if saved["cycle_no"] != sub["cycle_no"]:
                    raise BadRequest("STALE_CONVERSION_QUOTE", "تغيّرت الدورة. اطلب عرض تحويل جديد")
                request = dict(quote, units=conversion.allowance_units(
                    quote["sourceId"], conversion.fraction(quote["exact"]["sourceQuantity"])))
                if self._conversion_quote(sub, request) != quote:
                    raise BadRequest("STALE_CONVERSION_QUOTE", "تغيّر رصيدك. اطلب عرض تحويل جديد")
                # The confirmed journal row is the debit, credit, fee and exact residual.
                self.store.confirm_conversion(quote_id)
            return {"conversion": quote, "account": self.account(member_id)}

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
            net = self._conversion_net(sub)
            adjustments = {r: net.get((service, None), Fraction()) for r, service in conversion.RESOURCE_SERVICES.items()
                           if r != "intl_min"}
            proj = advisor.project(sub, today, adjustments)
            cycle_invs = [i for i in invs if i["cycle_no"] == sub["cycle_no"]]
            topup_paid = round(sum(i["total"] for i in cycle_invs if i["kind"] == "topup"), 2)
            plan_paid = round(sum(i["total"] for i in cycle_invs if i["kind"] != "topup"), 2)
            start = date.fromisoformat(sub["cycle_start"])
            out["subscription"] = {
                "spec": sub["spec"],
                "quote": demo_plan.quote(card, sub["spec"]),
                "next_spec": sub.get("next_spec"),
                "next_quote": demo_plan.quote(card, sub["next_spec"]) if sub.get("next_spec") else None,
                "cycle": dict(pos, no=sub["cycle_no"], start=sub["cycle_start"],
                              renews_on=(start + timedelta(days=sub["cycle_days"])).isoformat()),
                "resources": [dict(proj[r], id=r, **RES_LABEL[r]) for r in RESOURCES],
                "conversion_balances": [],
                "spend": {"plan": plan_paid, "topups": topup_paid, "total": round(plan_paid + topup_paid, 2)},
                "unl_topup": {"active": proj["data_gb"]["unlimited"],
                              "price": sar(card.unl_data_price(pos["days_left"], sub["cycle_days"])),
                              "days_left": pos["days_left"]},
            }
            for resource in out["subscription"]["resources"]:
                key = resource["id"]
                if adjustments.get(key) and not resource["unlimited"]:
                    service = conversion.RESOURCE_SERVICES[key]
                    resource["conversion_units"] = conversion.allowance_units(
                        service, self._finite_balance(sub, key, adjustments[key]))
                    resource["conversion_available_units"] = conversion.allowance_units(
                        service, sub["spec"][key] + sub["added"].get(key, 0) + adjustments[key])
            merged = {conversion.RESOURCE_SERVICES[r["id"]] for r in out["subscription"]["resources"]
                      if not r["unlimited"] and r["id"] != "intl_min"}
            for (service, country), amount in net.items():
                if amount <= 0 or (not country and service in merged):
                    continue
                item = conversion.TARIFF["services"][service]
                out["subscription"]["conversion_balances"].append({
                    "service": service, "country": country, "label": item["label_ar"], "unit": item["unit"],
                    "quantity": conversion.exact(amount),
                })
            out["suggestions"] = {
                "topup": advisor.topup_suggestion(card, proj, pos),
                "resize": None if out["subscription"]["quote"].get("pending_lines") else
                advisor.resize_suggestion(card, sub, proj, pos, topup_paid),
            }
            return out

    @staticmethod
    def _inv_summary(i: dict) -> dict:
        summary = {k: i[k] for k in ("number", "kind", "kind_label", "issued_at", "total", "cycle_no")}
        if i.get("pending_lines"):
            summary["pricing_pending"] = True
        return summary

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

    def subscribe(self, member_id: str, spec: dict, demo_options=None) -> dict:
        with self.lock:
            m = self._member(member_id)
            if self.store.subscription(member_id):
                raise BadRequest("already_subscribed", "عندك باقة فعّالة. عدّل باقة الدورة الجاية بدلها")
            q = self._subscription_quote(spec, demo_options)
            when = self.now()
            with self.store.transaction():
                self.store.put_subscription({
                    "member_id": member_id, "spec": q["spec"], "next_spec": None, "cycle_no": 1,
                    "cycle_start": when.date().isoformat(), "cycle_days": config.CYCLE_DAYS,
                    "used": {r: 0 for r in RESOURCES}, "added": {r: 0 for r in RESOURCES},
                    "started_at": when.isoformat(),
                    "conversion_tariff": conversion.TARIFF["version"],
                })
                inv = self._issue(m, "subscription", q, 1, when, self._period(when.date(), config.CYCLE_DAYS))
        return {"invoice": inv, "account": self.account(member_id)}

    def set_next_plan(self, member_id: str, spec: dict, demo_options=None) -> dict:
        with self.lock:
            self._member(member_id)
            sub = self._require_sub(member_id)
            q = self._subscription_quote(spec, demo_options)
            if q.get("pending_lines"):
                raise BadRequest("pricing_pending", "تسعير الخيارات المحددة غير متاح حالياً")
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
        net = self._conversion_net(sub)
        for r in RESOURCES:
            used = conversion.fraction(sub["used"].get(r, 0))
            more = conversion.fraction(pace.get(r, 0))
            remaining = self._finite_balance(sub, r, net.get((conversion.RESOURCE_SERVICES[r], None), Fraction()))
            if remaining is not None:
                more = max(Fraction(), min(more, remaining))
            amount = used + more
            sub["used"][r] = float(amount) if (amount * 1000).denominator == 1 else conversion.exact(amount)

    def _renew(self, card: RateCard, sub: dict) -> dict:
        m = self._member(sub["member_id"])
        start = date.fromisoformat(sub["cycle_start"]) + timedelta(days=sub["cycle_days"])
        spec = sub.get("next_spec") or sub["spec"]
        q = demo_plan.quote(card, spec)
        sub.update({"spec": q["spec"], "next_spec": None, "cycle_no": sub["cycle_no"] + 1,
                    "cycle_start": start.isoformat(), "used": {r: 0 for r in RESOURCES},
                    "added": {r: 0 for r in RESOURCES}, "conversion_tariff": conversion.TARIFF["version"]})
        self.store.put_subscription(sub)
        when = datetime.combine(start, self.now().time())
        inv = self._issue(m, "renewal", q, sub["cycle_no"], when, self._period(start, sub["cycle_days"]))
        return {"member": m["id"], "invoice": inv["number"], "total": inv["total"],
                "pricing_pending": bool(inv.get("pending_lines"))}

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
        plans = [(s, demo_plan.quote(card, s["spec"])) for s in subs]
        bills = [q["total"] for _, q in plans]
        return {
            "kpis": k,
            "avg_bill": round(sum(bills) / len(bills), 2) if bills else 0,
            "subscribers": [{"member": s["member_id"], "name": names.get(s["member_id"]),
                             "spec": s["spec"], "total": q["total"],
                             "pricing_pending": bool(q.get("pending_lines")),
                             "cycle_no": s["cycle_no"]} for s, q in plans],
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
                self.store.put_setting("fee_defaults_v8", True)
