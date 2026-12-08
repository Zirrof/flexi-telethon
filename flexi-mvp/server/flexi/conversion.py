"""Exact v8 conversion calculations. The purchase rate card is independent."""
from datetime import datetime
from fractions import Fraction
import json
from math import ceil
from pathlib import Path
import re


TARIFF = json.loads(Path(__file__).with_name("flexi_rates_v1.json").read_text(encoding="utf-8"))
INITIAL_VERSION = "flexi-telecom-all-services-topup-v8"
RESOURCE_SERVICES = {"data_gb": "DATA_GENERAL", "local_min": "LOCAL_MIN", "intl_min": "INTL_MIN"}


class ConversionError(ValueError):
    pass


def fraction(value):
    if isinstance(value, dict):
        return Fraction(int(value["numerator"]), int(value["denominator"]))
    return Fraction(str(value))


def exact(value):
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def fixed(value, places=12):
    scale = 10 ** places
    rounded = int(value * scale + Fraction(1, 2))
    whole, decimal = divmod(rounded, scale)
    return f"{whole}.{decimal:0{places}d}"


def parse_quantity(value):
    if isinstance(value, dict):
        if not re.fullmatch(r"[0-9]{1,64}", str(value.get("numerator"))) or not re.fullmatch(
                r"[1-9][0-9]{0,63}", str(value.get("denominator"))):
            raise ConversionError("INVALID_EXACT_QUANTITY")
    elif not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,64}(\.[0-9]{1,64})?", value):
        raise ConversionError("USE_NONNEGATIVE_DECIMAL_STRING")
    return fraction(value)


def resolve(service_id, country_code=None, tariff=TARIFF):
    base = tariff["services"].get(service_id) if isinstance(service_id, str) else None
    if not base:
        raise ConversionError("UNKNOWN_SERVICE")
    service = dict(base, country=None, tier=None, multiplier=None)
    if base.get("requires_country"):
        if not isinstance(country_code, str) or not re.fullmatch("[A-Z]{2}", country_code) or country_code == "SA":
            raise ConversionError("SELECT_FOREIGN_COUNTRY")
        service["country"] = country_code
        override = base.get("country_overrides", {}).get(country_code)
        reference = base.get("monthly_reference", {})
        if override:
            service.update(override)
        elif country_code in reference.get("countries", []):
            service.update(reference)
        policy = tariff.get("country_tier_policy")
        if policy and service_id in ("INTL_MIN", "ROAMING_DATA"):
            country = tariff["country_tiers"].get(country_code)
            if not country:
                raise ConversionError("COUNTRY_PRICE_UNAVAILABLE")
            tier = country["tier"]
            multiplier = policy["tiers"][tier]["multiplier"]
            key = "international_base_price_ex_vat" if service_id == "INTL_MIN" else "roaming_base_price_ex_vat"
            service.update(tier=tier, multiplier=multiplier,
                           price=exact(fraction(policy[key]) * fraction(multiplier)))
    if not service.get("price"):
        raise ConversionError("COUNTRY_PRICE_UNAVAILABLE" if base.get("requires_country")
                              else "SERVICE_UNIT_PRICE_UNAVAILABLE")
    service["price"] = fraction(service["price"])
    service["step"] = fraction(service["delivery_step"])
    service["assumption"] = bool(re.search("assumption|conflict", service["evidence"]))
    return service


def quote(request, tariff=TARIFF, *, inverse=False):
    source_id, target_id = request.get("sourceId"), request.get("targetId")
    if request.get("tariffVersion") != tariff["version"]:
        raise ConversionError("TARIFF_VERSION_MISMATCH")
    if isinstance(source_id, str) and source_id in tariff["services"] and not tariff["services"][source_id]["can_switch_out"]:
        raise ConversionError("SOURCE_IS_INTO_ONLY")
    if request.get("membershipPaidForCycle") is not True:
        raise ConversionError("MEMBERSHIP_NOT_ACTIVE")
    if request.get("sourceOrigin") != "flexi_paid":
        raise ConversionError("SOURCE_NOT_ELIGIBLE")
    if request.get("sourceTariffVersion") != tariff["version"]:
        raise ConversionError("SOURCE_TARIFF_VERSION_MISMATCH")
    source = resolve(source_id, tariff=tariff)
    target = resolve(target_id, request.get("countryCode"), tariff)
    if not target["can_switch_in"]:
        raise ConversionError("TARGET_NOT_ALLOWED")
    if source_id == target_id:
        raise ConversionError("SAME_SERVICE")
    rate = fraction(tariff["switch_fee"])
    if not 0 <= rate < 1:
        raise ConversionError("INVALID_FEE")
    available = parse_quantity(request.get("availableQuantity"))
    if not request.get("asOf") or not request.get("sourceExpiresAt"):
        raise ConversionError("EXPIRY_AND_TIME_REQUIRED")
    try:
        now, expiry = (datetime.fromisoformat(request[key].replace("Z", "+00:00"))
                       for key in ("asOf", "sourceExpiresAt"))
        valid = expiry > now
    except (ValueError, TypeError, AttributeError):
        valid = False
    if not valid:
        raise ConversionError("BALANCE_EXPIRED_OR_INVALID_TIME")

    quantity = parse_quantity(request.get("targetQuantity" if inverse else "sourceQuantity"))
    if quantity <= 0:
        raise ConversionError("QUANTITY_MUST_BE_POSITIVE")
    step = target["step"] if inverse else source["step"]
    if (quantity / step).denominator != 1:
        raise ConversionError("QUANTITY_NOT_MULTIPLE_OF_DELIVERY_STEP")
    ratio = source["price"] * (1 - rate) / target["price"]
    if inverse:
        target_quantity = quantity
        source_quantity = ceil(quantity / ratio / source["step"]) * source["step"]
    else:
        source_quantity = quantity
        target_quantity = (quantity * ratio // target["step"]) * target["step"]
        if not target_quantity:
            raise ConversionError("BELOW_MINIMUM_TARGET_QUANTITY")
    if source_quantity > available:
        raise ConversionError("INSUFFICIENT_REMAINING_ALLOWANCE")

    source_value = source_quantity * source["price"]
    fee = source_value * rate
    net = source_value - fee
    target_value = target_quantity * target["price"]
    residual = net - target_value
    if residual < 0:
        raise ConversionError("NEGATIVE_CUSTOMER_RESIDUAL")
    values = dict(sourceQuantity=source_quantity, targetQuantity=target_quantity, sourceValueSAR=source_value,
                  switchingFeeSAR=fee, targetValueSAR=target_value, customerRoundingCreditSAR=residual)
    assumption = source["assumption"] or target["assumption"]
    return {
        **{key: fixed(value) for key, value in values.items()},
        "exact": {key: exact(value) for key, value in values.items()},
        "tariffVersion": tariff["version"], "status": "prototype_quote",
        "sourceId": source_id, "targetId": target_id, "countryCode": target["country"],
        "countryTier": target["tier"], "countryMultiplier": target["multiplier"],
        "countryReferenceVerified": target.get("country_reference_verified"),
        "targetUnit": target["unit"], "sourcePriceExVat": fixed(source["price"]),
        "targetPriceExVat": fixed(target["price"]), "feeRate": fixed(rate, 4),
        "valueAfterFeeSAR": fixed(net), "mathematicalTargetQuantityBeforeDeliveryRounding": fixed(net / target["price"]),
        "expiresAt": request["sourceExpiresAt"], "containsModelAssumption": assumption,
        "pricingKind": target["evidence"],
        "pricingLabel": ("الحساب يتضمن سعرًا تقديريًا للنموذج" if assumption
                         else "سعر مرجعي مشتق من عينة تجزئة"),
        "destinationScope": "selected_country" if target["country"] else "local",
        "destinationAvailabilityConfirmed": False, "productionActivationAllowed": False, "notes": [],
    }


def allowance_units(service_id, quantity):
    """Whole delivery units (MB, seconds or SMS segments) for the display."""
    return quantity // fraction(TARIFF["services"][service_id]["delivery_step"])


def balances(transfers):
    net = {}
    for transfer in transfers:
        source = (transfer["sourceId"], None)
        destination = (transfer["targetId"], transfer["countryCode"])
        net[source] = net.get(source, Fraction()) - fraction(transfer["exact"]["sourceQuantity"])
        net[destination] = net.get(destination, Fraction()) + fraction(transfer["exact"]["targetQuantity"])
    return net
