"""Pricing engine: a rate card turns a plan the customer builds (or a top-up)
into invoice lines. Pure functions, integer halalas.

A plan spec:   {"data_gb": 25, "local_min": 300, "intl_min": 0}
A top-up spec: {"data_gb": 3 | "unl", "local_min": 0, "intl_min": 0}

Unlimited data is not part of a plan: it is a top-up that lasts until the
cycle renews, priced for the days left.
"""
from __future__ import annotations

import copy
from typing import List, Optional

from . import config

UNL = "unl"
RESOURCES = ("data_gb", "local_min", "intl_min")
CARD_KEY = {"data_gb": "data", "local_min": "local_min", "intl_min": "intl_min"}


class PricingError(ValueError):
    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details


# -- money & words ---------------------------------------------------------------------

def sar(halalas: int) -> float:
    return round(halalas / 100.0, 2)


def fmt_sar(h: int) -> str:
    return "%.2f" % (h / 100.0)


def ar_count(n: int, one: str, few: str, two: Optional[str] = None) -> str:
    """Arabic counted noun: 3-10 take the plural."""
    if n == 2 and two:
        return two
    return "%s %s" % ("{:,}".format(n), few if 3 <= n <= 10 else one)


def days_ar(n: int) -> str:
    n = int(n)
    if n <= 0:
        return "اليوم"
    if n == 1:
        return "يوم"
    if n == 2:
        return "يومين"
    if n <= 10:
        return "%d أيام" % n
    return "%d يومًا" % n


def qty_text(res: str, q) -> str:
    if q == UNL:
        return "غير محدودة"
    if res == "data_gb":
        return "%s جيجا" % "{:,}".format(q)
    return ar_count(q, "دقيقة", "دقائق", "دقيقتين")


# -- rate card -----------------------------------------------------------------------

def tiered(tiers: List[dict], qty: int) -> int:
    total, prev = 0, 0
    for t in tiers:
        if qty <= prev:
            break
        total += (min(qty, t["upto"]) - prev) * t["price"]
        prev = t["upto"]
    return total


class RateCard:
    def __init__(self, raw: dict):
        self.raw = copy.deepcopy(raw)
        self._validate()

    @classmethod
    def default(cls) -> "RateCard":
        return cls(config.RATE_CARD)

    def __getitem__(self, key):
        return self.raw[key]

    def _validate(self) -> None:
        r = self.raw

        def money(v, what):
            if not isinstance(v, int) or v < 0:
                raise PricingError("invalid_rate_card", "سعر غير صالح: %s" % what)
        for key in ("line_base", "flexi_fee", "topup_fee"):
            money(r[key], key)
        for key in ("data", "local_min", "intl_min"):
            spec = r[key]
            prev = 0
            for t in spec["tiers"]:
                money(t["price"], key)
                if t["upto"] <= prev:
                    raise PricingError("invalid_rate_card", "شرائح %s لازم تكون تصاعدية" % key)
                prev = t["upto"]
            if prev < spec["max"]:
                raise PricingError("invalid_rate_card", "الشرائح ما تغطي الحد الأعلى لـ %s" % key)
        for key, v in r["topup_unit"].items():
            money(v, "topup_unit." + key)
        if r["topup_unit"]["data_unl"] <= r["topup_unit"]["data"] * r["topup_max"]["data"]:
            raise PricingError("invalid_rate_card",
                               "سعر البيانات غير المحدودة لازم يكون أعلى من سعر أكبر شحنة بيانات")

    # -- specs --------------------------------------------------------------------
    def normalize_plan(self, spec: dict) -> dict:
        if not isinstance(spec, dict):
            raise PricingError("invalid_plan", "الباقة غير صالحة")
        out = {res: self._quantity(res, spec.get(res, 0)) for res in RESOURCES}
        if out["data_gb"] < self.raw["data"]["min"]:
            raise PricingError("invalid_plan", "أقل باقة فيها %d جيجا" % self.raw["data"]["min"])
        return out

    def _quantity(self, res: str, value) -> int:
        spec = self.raw[CARD_KEY[res]]
        if value == UNL:
            raise PricingError("invalid_plan", "«غير محدود» متاح كشحن فقط، مو في الباقة")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
            raise PricingError("invalid_plan", "كمية غير صالحة")
        value = int(value)
        if value < 0 or value > spec["max"] or value % spec["step"]:
            raise PricingError("invalid_plan", "الكمية لازم تكون بين 0 و%d بخطوات %d" % (spec["max"], spec["step"]))
        return value

    def normalize_topup(self, spec: dict, data_unl_active: bool = False) -> dict:
        if not isinstance(spec, dict):
            raise PricingError("invalid_topup", "الشحنة غير صالحة")
        out = {}
        for res in RESOURCES:
            v = spec.get(res, 0) or 0
            if res == "data_gb" and v == UNL:
                if data_unl_active:
                    raise PricingError("invalid_topup", "بياناتك غير محدودة حتى التجديد")
                out[res] = UNL
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or v < 0:
                raise PricingError("invalid_topup", "كمية غير صالحة")
            v = int(v)
            card = self.raw[CARD_KEY[res]]
            if v % card["step"] or v > self.raw["topup_max"][CARD_KEY[res]]:
                raise PricingError("invalid_topup", "الكمية لازم تكون بخطوات %d وحدها الأعلى %d"
                                   % (card["step"], self.raw["topup_max"][CARD_KEY[res]]))
            if v and res == "data_gb" and data_unl_active:
                raise PricingError("invalid_topup", "بياناتك غير محدودة حتى التجديد")
            out[res] = v
        if not any(out.values()):
            raise PricingError("invalid_topup", "اختر كمية تشحنها")
        return out

    # -- prices -------------------------------------------------------------------
    def resource_price(self, res: str, qty: int) -> int:
        return tiered(self.raw[CARD_KEY[res]]["tiers"], qty)

    def unl_data_price(self, days_left: int, cycle_days: int = config.CYCLE_DAYS) -> int:
        """Unlimited data until renewal: the full-cycle price, for the days left."""
        days_left = max(1, min(int(days_left), cycle_days))
        return int(round(self.raw["topup_unit"]["data_unl"] * days_left / cycle_days))

    def price_plan(self, spec: dict, include_fee: bool = True) -> dict:
        p = self.normalize_plan(spec)
        lines = [line("base", "الخط الأساسي", "رقم + شبكة 5G + رسائل محلية غير محدودة", self.raw["line_base"])]
        lines.append(line("data_gb", "بيانات محلية", qty_text("data_gb", p["data_gb"]),
                          self.resource_price("data_gb", p["data_gb"])))
        if p["local_min"]:
            lines.append(line("local_min", "دقائق محلية", qty_text("local_min", p["local_min"]) + " لكل الشبكات",
                              self.resource_price("local_min", p["local_min"])))
        if p["intl_min"]:
            lines.append(line("intl_min", "دقائق دولية", qty_text("intl_min", p["intl_min"]),
                              self.resource_price("intl_min", p["intl_min"])))
        plan_total = sum(l["amount_h"] for l in lines)
        if include_fee:
            lines.append(line("flexi_fee", "رسوم اشتراك Flexi", "لكل دورة (4 أسابيع)", self.raw["flexi_fee"]))
        return totals(lines, spec=p, plan_h=plan_total)

    def price_topup(self, spec: dict, days_left: int = config.CYCLE_DAYS,
                    cycle_days: int = config.CYCLE_DAYS, data_unl_active: bool = False) -> dict:
        t = self.normalize_topup(spec, data_unl_active)
        unit = self.raw["topup_unit"]
        lines = []
        if t["data_gb"] == UNL:
            lines.append(line("data_gb", "بيانات غير محدودة",
                              "حتى التجديد (%s) · %s ر.س للدورة كاملة" % (days_ar(days_left), fmt_sar(unit["data_unl"])),
                              self.unl_data_price(days_left, cycle_days)))
        for res, label in (("data_gb", "بيانات إضافية"), ("local_min", "دقائق محلية إضافية"),
                           ("intl_min", "دقائق دولية إضافية")):
            if t[res] and t[res] != UNL:
                u = unit[CARD_KEY[res]]
                lines.append(line(res, label, "%s × %s ر.س" % (qty_text(res, t[res]), fmt_sar(u)), t[res] * u))
        units_total = sum(l["amount_h"] for l in lines)
        lines.append(line("topup_fee", "رسوم الشحن", "رسوم ثابتة لكل عملية شحن", self.raw["topup_fee"]))
        return totals(lines, spec=t, plan_h=units_total)

    def to_dict(self) -> dict:
        return {"raw": copy.deepcopy(self.raw), "cycle_days": config.CYCLE_DAYS}


# -- line helpers ---------------------------------------------------------------------

def line(lid: str, label: str, detail: str, amount_h: int) -> dict:
    return {"id": lid, "label": label, "detail": detail, "amount_h": amount_h, "amount": sar(amount_h)}


def totals(lines: List[dict], spec: dict, plan_h: int) -> dict:
    total = sum(l["amount_h"] for l in lines)
    return {
        "spec": spec,
        "lines": lines,
        "subtotal_h": plan_h,  # plan (or top-up units) before the Flexi / top-up fee
        "subtotal": sar(plan_h),
        "total_h": total,
        "total": sar(total),
    }
