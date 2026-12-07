"""Reproduce the Flexi pricing research:  python3 research/pricing_fit.py

1. Fits a unit rate card (line base + per-GB tiers) to official KSA prepaid
   prices (stc, Virgin, Zain, Mobily), read on 7 Dec 2026, VAT included, 4 weeks.
2. Tests the Flexi rate card + Flexi fee against the cheapest fixed plan that
   covers each need, across the whole market and per operator.
"""
import statistics as st

UNL = 10 ** 6

# Minutes and social are priced from Zain/Virgin plan builders (in-bundle marginal rates).
def minutes_value(x):
    if x >= UNL:
        return 30.0
    return 0.02 * min(x, 1000) + 0.01 * max(0, min(x, 2000) - 1000)


SOCIAL = {"unl": 8.0, "part": 4.0, "apps": 5.0}

# (operator, plan, GB, social, local minutes, price incl. VAT)
OFFICIAL = [
    ("stc", "sawa basic", 1, "part", 100, 34.5), ("stc", "sawa 50", 2, "part", 320, 57.5),
    ("stc", "sawa like plus", 20, "part", 600, 86.25), ("stc", "sawa captain", 30, "apps", 630, 97.75),
    ("stc", "sawa 90", 35, "unl", 720, 103.5), ("stc", "sawa share plus", 40, "part", 1540, 132.25),
    ("stc", "sawa 120", 45, "apps", 1300, 138), ("stc", "sawa 150", 70, "unl", 1180, 172.5),
    ("stc", "sawa 175", 85, "unl", 1200, 201.25), ("stc", "sawa star plus", 127, "unl", 1450, 276),
    ("virgin", "baqah 45", 3, "part", 250, 51.75), ("virgin", "baqah 70", 20, "part", 350, 80.5),
    ("virgin", "baqah 90", 30, "unl", 450, 103.5), ("virgin", "baqah 100", 40, "unl", 750, 115),
    ("virgin", "baqah 110", 45, "unl", 745, 126.5), ("virgin", "baqah 150", 55, "unl", UNL, 172.5),
    ("virgin", "baqah 185", 80, "unl", UNL, 212.75),
    ("mobily", "prepaid 30", 1, "part", 100, 34.5),
]
# Zain "Build Your Own Plan": data tier price (with 100+150 min) + minutes upgrade.
ZAIN_DATA = {2: 49.0, 15: 80.01, 30: 104.01, 55: 139.0, 80: 184.0, UNL: 379.01}
ZAIN_MIN = {250: 0.0, 500: 7.0, 1500: 15.0, UNL: 30.0}
for g, p in ZAIN_DATA.items():
    for m, a in ZAIN_MIN.items():
        OFFICIAL.append(("zain", "byop %s/%s" % ("unl" if g == UNL else g, "unl" if m == UNL else m),
                         g, "part" if g == 2 else "unl", m, round(p + a, 2)))

# Plans a new customer can buy (promos for new customers only are left out).
FIXED = [p for p in OFFICIAL if p[1] not in ("sawa 50", "sawa 90")]
FIXED += [("stc", "sawa hero", UNL, "unl", UNL, 414), ("virgin", "baqah 365", UNL, "unl", UNL, 419.75)]

# Flexi rate card (SAR incl. VAT, 4 weeks)
BASE, GB_FIRST10, GB_AFTER10, FLEXI_FEE = 29.0, 2.5, 1.5, 5.75


def flexi_plan(gb, mins, social=8.0):
    return BASE + GB_FIRST10 * min(gb, 10) + GB_AFTER10 * max(0, gb - 10) + minutes_value(mins) + social


def fit():
    pts = [p for p in OFFICIAL if p[2] < UNL]
    feats = lambda g: [1.0, min(g, 10), max(0, min(g, 50) - 10), max(0, g - 50)]
    X = [feats(p[2]) for p in pts]
    y = [p[5] - minutes_value(p[4]) - SOCIAL[p[3]] for p in pts]
    n = 4
    M = [[sum(X[k][i] * X[k][j] for k in range(len(X))) for j in range(n)] + [sum(X[k][i] * y[k] for k in range(len(X)))]
         for i in range(n)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[piv] = M[piv], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                M[r] = [a - f * b for a, b in zip(M[r], M[c])]
    coef = [M[i][n] / M[i][i] for i in range(n)]
    errs = [abs(sum(a * b for a, b in zip(feats(p[2]), coef)) + minutes_value(p[4]) + SOCIAL[p[3]] - p[5]) / p[5]
            for p in pts]
    return coef, st.mean(errs), len(pts)


def compare(plans):
    gbs = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 18, 20, 22, 25, 28, 30, 33, 35, 38, 40, 45, 50, 60, 70, 80, 90, 100]
    mins = [100, 150, 200, 300, 400, 500, 600, 800, 1000, 1200, 1500]
    out = []
    for g in gbs:
        for m in mins:
            ok = [p for p in plans if p[2] >= g and p[4] >= m]
            if ok:
                out.append(min(p[5] for p in ok) - flexi_plan(g, m) - FLEXI_FEE)
    return out


if __name__ == "__main__":
    coef, err, n = fit()
    print("Market fit on %d official plans: base %.2f | 1-10GB %.2f/GB | 11-50GB %.2f/GB | 51+GB %.2f/GB | mean error %.1f%%"
          % (n, coef[0], coef[1], coef[2], coef[3], 100 * err))
    s = compare(FIXED)
    print("Flexi (plan + %.2f fee) vs cheapest plan in the whole market: cheaper in %d%% of %d needs, median saving %.2f SAR"
          % (FLEXI_FEE, round(100 * sum(x > 0 for x in s) / len(s)), len(s), st.median(s)))
    for op in ("stc", "virgin", "zain"):
        s = compare([p for p in FIXED if p[0] == op])
        print("  vs %-6s own plans: cheaper in %d%% of needs, median saving %.2f SAR"
              % (op, round(100 * sum(x > 0 for x in s) / len(s)), st.median(s)))
