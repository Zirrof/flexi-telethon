"""Default rate card and policies for the Flexi token economy.

All SAR figures are hypothetical demo assumptions, not real operator data.
Replace them with real list prices and provider costs when available: every
token rate, tier, fee and margin figure is derived from these numbers.
"""

# The token is anchored to one local minute: 1 local minute = 1 token.
ANCHOR_FEATURE = "local_min"

# Margin guard: no token may cost the provider more than this to fulfil.
# The engine raises a feature's token price until it respects the guard.
MAX_COST_PER_TOKEN_SAR = 0.06

# Spread tiers by fulfilment cost per token (SAR). Swapping INTO a cheap
# feature is free; swapping into a costly one carries a visible fee.
TIERS = [
    {"id": "green", "max_cpt": 0.030, "fee_pct": 0.00, "label": "هامش مرتفع"},
    {"id": "amber", "max_cpt": 0.050, "fee_pct": 0.05, "label": "هامش متوسط"},
    {"id": "red", "max_cpt": None, "fee_pct": 0.15, "label": "مكلف علينا"},
]

FEATURES = [
    {
        "id": "local_min", "qty_suffix": "محلية", "name": "دقائق محلية", "short": "محلي",
        "unit": "min", "unit_ar": "دقيقة", "unit_ar_pl": "دقائق",
        "kind": "consumable", "list_price": 0.25, "cost": 0.025, "icon": "phone",
        "note": "مكالمات داخل المملكة",
    },
    {
        "id": "intl_min", "qty_suffix": "دولية", "name": "دقائق دولية", "short": "دولي",
        "unit": "min", "unit_ar": "دقيقة", "unit_ar_pl": "دقائق",
        "kind": "consumable", "list_price": 1.50, "cost": 0.35, "icon": "globe",
        "note": "مكالمات خارج المملكة",
    },
    {
        "id": "data", "qty_suffix": "بيانات", "name": "بيانات محلية", "short": "بيانات",
        "unit": "GB", "unit_ar": "جيجا", "unit_ar_pl": "جيجا",
        "kind": "consumable", "list_price": 3.00, "cost": 0.40, "icon": "data",
        "note": "إنترنت لكل التطبيقات",
    },
    {
        "id": "social", "qty_suffix": "سوشيال", "name": "بيانات سوشيال", "short": "سوشيال",
        "unit": "GB", "unit_ar": "جيجا", "unit_ar_pl": "جيجا",
        "kind": "consumable", "list_price": 1.50, "cost": 0.15, "icon": "chat",
        "note": "تطبيقات التواصل فقط",
    },
    {
        "id": "roaming", "qty_suffix": "تجوال", "name": "تجوال الخليج", "short": "تجوال",
        "unit": "GB", "unit_ar": "جيجا", "unit_ar_pl": "جيجا",
        "kind": "consumable", "list_price": 25.00, "cost": 7.00, "icon": "plane",
        "note": "بيانات في دول الخليج",
    },
    {
        "id": "streaming", "qty_suffix": "بث", "name": "اشتراك بث", "short": "بث",
        "unit": "month", "unit_ar": "شهر", "unit_ar_pl": "أشهر",
        "kind": "subscription", "list_price": 30.00, "cost": 5.00, "icon": "play",
        "note": "أفلام ومسلسلات ورياضة",
    },
    {
        "id": "insurance", "qty_suffix": "تأمين", "name": "تأمين الجهاز", "short": "تأمين",
        "unit": "month", "unit_ar": "شهر", "unit_ar_pl": "أشهر",
        "kind": "subscription", "list_price": 25.00, "cost": 10.00, "icon": "shield",
        "note": "كسر الشاشة والسرقة",
    },
    {
        "id": "support", "qty_suffix": "دعم أولوية", "name": "دعم أولوية", "short": "دعم",
        "unit": "month", "unit_ar": "شهر", "unit_ar_pl": "أشهر",
        "kind": "subscription", "list_price": 15.00, "cost": 1.50, "icon": "headset",
        "note": "رد خلال دقيقة بدون انتظار",
    },
    {
        "id": "voucher", "qty_suffix": "شريك", "name": "قسائم الشركاء", "short": "قسائم",
        "unit": "voucher", "unit_ar": "قسيمة", "unit_ar_pl": "قسائم",
        "kind": "voucher", "list_price": 10.00, "cost": 0.50, "icon": "ticket",
        "note": "قسيمة 10 ر.س في مطاعم وتوصيل",
    },
]

PLANS = {
    "plus150": {
        "name": "بلس 150", "fee_sar": 150,
        "allowances": {"local_min": 500, "intl_min": 60, "data": 40, "social": 20,
                       "streaming": 1, "support": 1},
    },
    "max250": {
        "name": "ماكس 250", "fee_sar": 250,
        "allowances": {"local_min": 1000, "intl_min": 150, "data": 100, "social": 50,
                       "streaming": 1, "insurance": 1, "support": 1},
    },
}

# Token packs: tiered bonus (bigger pack, bigger bonus) instead of a flat "50 free".
PACKS = [
    {"id": "p100", "tokens": 100, "bonus": 0, "price_sar": 25},
    {"id": "p200", "tokens": 200, "bonus": 20, "price_sar": 50},
    {"id": "p400", "tokens": 400, "bonus": 100, "price_sar": 100},
    {"id": "p800", "tokens": 800, "bonus": 320, "price_sar": 200},
]

POLICY = {
    # Share of a plan's token value a member may convert per billing cycle.
    "conversion_cap_ratio": 0.5,
    # Days until a token lot expires, by how it was obtained.
    "lot_expiry_days": {"purchase": 365, "conversion": 60, "bonus": 30, "gift": 30},
    # Bonus and gift tokens can only be spent on these tiers (never on costly features).
    "restricted_tiers_allowed": ["green", "amber"],
    # Roaming need estimate for an upcoming trip.
    "roaming_gb_per_day": 0.5,
    # Retention gift sizes by churn level.
    "retention_gift_tokens": {"high": 100, "medium": 50, "low": 0},
}
