"""Default rate card and policies for Flexi: build-your-own plan + fee + top-up.

Prices are the final prices the customer pays, stored in halalas
(1 SAR = 100 halalas) so invoices always add up.

Where the numbers come from: research/PRICING_RESEARCH.md. Unit rates are
fitted to official KSA prepaid plans read on 7 Dec 2026. The operator can
change all of them from its console.
"""

CYCLE_DAYS = 28  # "4 weeks", the KSA prepaid standard

# White-label: Flexi runs inside an operator's app and invoices carry the
# operator's name. This operator is fictional, for the demo only.
OPERATOR = {
    "name_ar": "واحة موبايل",
    "name_en": "Waha Mobile",
    "address": "الرياض، المملكة العربية السعودية",
}

# Assumption to confirm with the team: Flexi (the platform company) keeps this
# share of the Flexi fees and top-up fees. The operator keeps the rest and all
# plan revenue.
PLATFORM_SHARE = 0.30

RATE_CARD = {
    # Number + 5G access + unlimited local SMS.
    "line_base": 2900,
    "data": {
        "tiers": [{"upto": 10, "price": 250}, {"upto": 100, "price": 150}],  # per GB
        "min": 1, "max": 100, "step": 1,
    },
    "local_min": {
        "tiers": [{"upto": 1000, "price": 2}, {"upto": 1500, "price": 1}],  # per minute
        "min": 0, "max": 1500, "step": 50,
    },
    "intl_min": {
        "tiers": [{"upto": 500, "price": 15}],  # blended average across destinations
        "min": 0, "max": 500, "step": 25,
    },
    "flexi_fee": 575,   # per 4-week cycle
    "topup_fee": 500,   # per top-up
    # Top-ups are charged at the first-tier rate and last until the cycle ends.
    # Unlimited data exists only as a top-up: data_unl is the price of a full
    # cycle, charged for the days left until renewal.
    "topup_unit": {"data": 250, "local_min": 2, "intl_min": 15, "data_unl": 29900},
    "topup_max": {"data": 50, "local_min": 1000, "intl_min": 500},
}

POLICY = {
    # Smart sizing: suggest average of the last 3 months plus this buffer.
    "sizing_buffer": 0.10,
    # Suggest a smaller plan when the member is on track to use less than this share.
    "downsize_below": 0.60,
}
