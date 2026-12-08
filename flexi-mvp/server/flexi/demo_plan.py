"""Optional allowances for the simulated subscription flow."""
from . import config
from .pricing import UNL, PricingError, line, totals

LABELS = {
    "data_gb": "بيانات محلية",
    "local_min": "دقائق محلية",
    "intl_min": "دقائق دولية",
    "sms": "الرسائل المحلية",
}


def validate(options: dict) -> dict:
    if isinstance(options, dict):
        for key, value in options.items():
            if key in LABELS and value == UNL:
                continue
            if key == "sms" and type(value) is int and 0 <= value <= 500:
                continue
            break
        else:
            return options
    raise PricingError("invalid_demo_options", "خيارات الاشتراك التجريبي غير صالحة")


def unlimited(spec: dict, resource: str) -> bool:
    return spec.get("demo_options", {}).get(resource) == UNL


def quote(card, spec: dict) -> dict:
    base = card.price_plan(spec)
    options = spec.get("demo_options")
    if not options:
        return base
    lines = [item for item in base["lines"] if item["id"] not in options]
    fee = lines.pop()
    for key, label in LABELS.items():
        if options.get(key) == UNL:
            lines.append(line(key, label, "غير محدود", config.DEMO_UNLIMITED_PRICE_H))
    lines.append(fee)
    subtotal = sum(item["amount_h"] for item in lines if item["id"] != "flexi_fee")
    result = totals(lines, spec=dict(base["spec"], demo_options=options), plan_h=subtotal)
    if "sms" in options and options["sms"] != UNL:
        result["pending_lines"] = [{"id": "sms", "label": LABELS["sms"], "detail": "%d رسالة" % options["sms"]}]
    return result
