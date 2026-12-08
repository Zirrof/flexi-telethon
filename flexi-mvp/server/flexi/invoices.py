"""Invoices: one per payment (subscription, renewal, top-up), in the operator's
name, every line with its price.

Demo only: the operator is fictional.
"""
from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from . import config
from .pricing import sar

KINDS = {
    "subscription": "اشتراك Flexi",
    "renewal": "تجديد الباقة",
    "topup": "شحن إضافي",
}
FEE_LINES = ("flexi_fee", "topup_fee")


def economics(quote: dict) -> dict:
    """Who keeps what: the operator keeps the plan (or top-up units) and most of the fees."""
    fees = sum(l["amount_h"] for l in quote["lines"] if l["id"] in FEE_LINES)
    platform = int((Decimal(fees) * Decimal(str(config.PLATFORM_SHARE))).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return {
        "total": sar(quote["total_h"]),
        "fees": sar(fees),
        "units": sar(quote["total_h"] - fees),
        "platform": sar(platform),
        "operator": sar(quote["total_h"] - platform),
        "platform_share": config.PLATFORM_SHARE,
    }


def build(number: str, kind: str, member: dict, quote: dict, issued_at: datetime,
          cycle_no: int, period: Optional[dict] = None) -> dict:
    op = config.OPERATOR
    invoice = {
        "number": number,
        "kind": kind,
        "kind_label": KINDS[kind],
        "title": "فاتورة",
        "issued_at": issued_at.replace(microsecond=0).isoformat(),
        "seller": {"name": op["name_ar"], "name_en": op["name_en"], "address": op["address"]},
        "customer": {"id": member["id"], "name": member["name"], "phone": member["phone"]},
        "cycle_no": cycle_no,
        "period": period,
        "lines": [{k: l[k] for k in ("id", "label", "detail", "amount")} for l in quote["lines"]],
        "total": quote["total"],
        "payment": "مدى · دفع تجريبي",
        "economics": economics(quote),
        "spec": quote["spec"],
    }
    if quote.get("pending_lines"):
        invoice["pending_lines"] = quote["pending_lines"]
    return invoice
