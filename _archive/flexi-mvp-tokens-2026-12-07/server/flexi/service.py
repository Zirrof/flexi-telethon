"""Use cases. Every write runs under one lock inside one SQLite transaction,
and quotes are rebuilt from fresh state at execution time, so the UI can
never execute a stale price.
"""
from __future__ import annotations

import copy
import math
import threading
from datetime import datetime, timedelta
from typing import Callable, Dict, List, Optional

from . import advisor, config
from .engine import RateCard, RateCardError
from .exchange import TOKENS, ExchangeContext, QuoteError, build_quote, max_from_units
from .store import Store, iso


class NotFound(Exception):
    pass


class BadRequest(Exception):
    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details


class FlexiService:
    def __init__(self, db_path: str = ":memory:", clock: Optional[Callable[[], datetime]] = None):
        self.store = Store(db_path)
        self.lock = threading.RLock()
        self.clock = clock or datetime.now
        if not self.store.members():
            self.reset()

    # -- basics ------------------------------------------------------------
    def now(self) -> datetime:
        return self.clock().replace(microsecond=0)

    def card(self) -> RateCard:
        saved = self.store.get_setting("rate_card")
        if not saved:
            return RateCard.default()
        return RateCard(saved["features"], saved["max_cost_per_token"])

    def _member(self, member_id: str) -> dict:
        m = self.store.member(member_id)
        if not m:
            raise NotFound("member not found")
        return m

    @staticmethod
    def _plan(member: dict) -> dict:
        return config.PLANS[member["plan_id"]]

    # -- catalog -------------------------------------------------------------
    def catalog(self) -> dict:
        card = self.card()
        out = card.to_dict()
        out["packs"] = [self._pack_view(card, p) for p in config.PACKS]
        out["plans"] = [self._plan_view(card, pid) for pid in config.PLANS]
        out["policy"] = config.POLICY
        return out

    def matrix(self) -> dict:
        return self.card().matrix()

    @staticmethod
    def _pack_view(card: RateCard, pack: dict) -> dict:
        total = pack["tokens"] + pack["bonus"]
        worst = pack["tokens"] * card.max_cost_per_token + pack["bonus"] * card.max_restricted_cpt()
        return dict(pack, total=total,
                    bonus_pct=round(pack["bonus"] / pack["tokens"], 2),
                    sar_per_token=round(pack["price_sar"] / total, 4),
                    worst_case_cost_sar=round(worst, 2),
                    margin_floor=round(1 - worst / pack["price_sar"], 3))

    @staticmethod
    def _plan_view(card: RateCard, plan_id: str) -> dict:
        plan = config.PLANS[plan_id]
        tokens = card.plan_tokens(plan["allowances"])
        list_value = sum(u * card.feature(f)["list_price"] for f, u in plan["allowances"].items())
        worst = tokens * card.max_cost_per_token
        return {"id": plan_id, "name": plan["name"], "fee_sar": plan["fee_sar"],
                "allowances": plan["allowances"], "tokens": tokens,
                "list_value_sar": round(list_value, 2),
                "worst_case_cost_sar": round(worst, 2),
                "margin_floor": round(1 - worst / plan["fee_sar"], 3)}

    def members(self) -> List[dict]:
        return [{"id": m["id"], "name": m["name"], "tagline": m["tagline"],
                 "plan": self._plan(m)["name"], "featured": bool(m["signals"].get("featured"))}
                for m in self.store.members()]

    # -- context ---------------------------------------------------------------
    def _cap(self, card: RateCard, member: dict) -> dict:
        plan = self._plan(member)
        total = int(card.plan_tokens(plan["allowances"]) * config.POLICY["conversion_cap_ratio"])
        used = 0
        for t in self.store.transactions(member["id"], since=member["cycle_start"]):
            if t["kind"] in ("swap", "convert"):
                used += t["detail"]["from"]["tokens"]
        return {"total": total, "used": used, "remaining": max(0, total - used)}

    @staticmethod
    def _eligible(lot: dict, tier: Optional[str]) -> bool:
        return not lot["restricted"] or tier in config.POLICY["restricted_tiers_allowed"]

    def _context(self, card: RateCard, member: dict) -> ExchangeContext:
        allowances = self.store.allowances(member["id"])
        lots = self.store.live_lots(member["id"], self.now())
        cap = self._cap(card, member)

        def remaining(fid: str) -> float:
            a = allowances.get(fid)
            return 0.0 if not a else a["included"] + a["added"] - a["converted"] - a["used"]

        def spendable(tier: str) -> int:
            return sum(l["tokens_remaining"] for l in lots if self._eligible(l, tier))

        return ExchangeContext(remaining=remaining, spendable=spendable, cap_remaining=cap["remaining"])

    # -- wallet view -------------------------------------------------------------
    def wallet(self, member_id: str) -> dict:
        with self.lock:
            member = self._member(member_id)
            card = self.card()
            plan = self._plan(member)
            ctx = self._context(card, member)
            now = self.now()
            proj = advisor.project(card, member, self.store.allowances(member_id), now.date())
            lots = self.store.live_lots(member_id, now)
            cap = self._cap(card, member)

        features = []
        plan_worth = 0
        for fid in card.order:
            p = proj[fid]
            if p["available"] <= 0 and p["included"] <= 0:
                continue
            whole = max(0, math.floor(round(p["remaining"], 6)))
            worth = whole * card.rate(fid).sell
            plan_worth += worth
            features.append({
                "feature": fid, "included": p["included"], "available": p["available"],
                "used": p["used"], "added": p["added"], "remaining": p["remaining"], "worth_tokens": worth,
                "max_convertible": max_from_units(card, ctx, fid),
                "usage_ratio": p["usage_ratio"], "surplus": p["surplus"],
                "shortfall": p["shortfall"], "engagement": p["engagement"],
            })

        balance = sum(l["tokens_remaining"] for l in lots)
        restricted = sum(l["tokens_remaining"] for l in lots if l["restricted"])
        by_source: Dict[str, int] = {}
        for l in lots:
            by_source[l["source"]] = by_source.get(l["source"], 0) + l["tokens_remaining"]
        next_expiry = None
        if lots:
            first = lots[0]
            days = (datetime.fromisoformat(first["expires_at"]) - now).days
            next_expiry = {"tokens": first["tokens_remaining"], "days": max(0, days),
                           "source": first["source"]}
        pos = advisor.cycle_position(member, now.date())
        renews = datetime.fromisoformat(member["cycle_start"]) + timedelta(days=member["cycle_days"])
        return {
            "member": {"id": member["id"], "name": member["name"], "tagline": member["tagline"]},
            "plan": {"id": member["plan_id"], "name": plan["name"], "fee_sar": plan["fee_sar"]},
            "cycle": dict(pos, renews_on=renews.date().isoformat()),
            "features": features,
            "tokens": {
                "balance": balance, "restricted": restricted, "unrestricted": balance - restricted,
                "by_source": by_source, "next_expiry": next_expiry,
                "lots": [{"id": l["id"], "source": l["source"], "remaining": l["tokens_remaining"],
                          "restricted": bool(l["restricted"]), "expires_at": l["expires_at"]} for l in lots],
            },
            "unified_balance": plan_worth + balance,
            "plan_worth_tokens": plan_worth,
            "cap": cap,
        }

    # -- exchange ---------------------------------------------------------------
    @staticmethod
    def _parse(body: dict) -> tuple:
        try:
            src, dst = body["from"], body["to"]
        except (KeyError, TypeError):
            raise BadRequest("invalid_request", "from and to are required")
        return src, body.get("amount"), dst, body.get("to_units")

    def quote(self, member_id: str, body: dict) -> dict:
        with self.lock:
            member = self._member(member_id)
            card = self.card()
            src, amount, dst, to_units = self._parse(body)
            return self._build(card, member, src, amount, dst, to_units)

    def _build(self, card, member, src, amount, dst, to_units) -> dict:
        try:
            return build_quote(card, self._context(card, member), src, amount, dst, to_units)
        except QuoteError as e:
            raise BadRequest(e.code, e.message, **e.details)

    def exchange(self, member_id: str, body: dict, at: Optional[datetime] = None) -> dict:
        with self.lock:
            member = self._member(member_id)
            card = self.card()
            src, amount, dst, to_units = self._parse(body)
            when = at or self.now()
            with self.store.transaction():
                q = self._build(card, member, src, amount, dst, to_units)
                draws = []
                if src != TOKENS:
                    self.store.adjust_allowance(member_id, src, converted=q["from"]["units"])
                if dst != TOKENS:
                    self.store.adjust_allowance(member_id, dst, added=q["to"]["units"])
                if q["tokens"]["from_wallet"]:
                    draws = self._draw(member_id, q["tokens"]["from_wallet"], q["destination_tier"], when)
                if q["tokens"]["to_wallet"]:
                    self._add_lot(member_id, "conversion", q["tokens"]["to_wallet"], False, when)
                detail = {k: q[k] for k in ("from", "to", "tokens", "destination_tier", "economics")}
                detail["draws"] = draws
                tx_id = self.store.add_transaction(member_id, q["kind"], when, detail)
        return {"transaction": {"id": tx_id, "kind": q["kind"], "created_at": iso(when), "detail": detail},
                "wallet": self.wallet(member_id)}

    def _draw(self, member_id: str, tokens: int, tier: Optional[str], when: datetime) -> List[dict]:
        need = tokens
        draws = []
        for lot in self.store.live_lots(member_id, when):
            if need == 0:
                break
            if not self._eligible(lot, tier):
                continue
            take = min(need, lot["tokens_remaining"])
            self.store.draw_from_lot(lot["id"], take)
            draws.append({"lot": lot["id"], "source": lot["source"], "tokens": take})
            need -= take
        if need:
            raise BadRequest("insufficient_tokens", "رصيد التوكن لا يكفي", needed=tokens)
        return draws

    def _add_lot(self, member_id: str, source: str, tokens: int, restricted: bool, when: datetime) -> int:
        days = config.POLICY["lot_expiry_days"][source]
        return self.store.add_lot(member_id, source, tokens, restricted, when, when + timedelta(days=days))

    # -- purchases and gifts -------------------------------------------------------
    def purchase(self, member_id: str, pack_id: str, at: Optional[datetime] = None) -> dict:
        pack = next((p for p in config.PACKS if p["id"] == pack_id), None)
        if not pack:
            raise BadRequest("unknown_pack", "باقة توكن غير معروفة")
        with self.lock:
            self._member(member_id)
            card = self.card()
            when = at or self.now()
            view = self._pack_view(card, pack)
            with self.store.transaction():
                self._add_lot(member_id, "purchase", pack["tokens"], False, when)
                if pack["bonus"]:
                    self._add_lot(member_id, "bonus", pack["bonus"], True, when)
                detail = {"pack_id": pack_id, "tokens": pack["tokens"], "bonus": pack["bonus"],
                          "price_sar": pack["price_sar"],
                          "economics": {"revenue_sar": pack["price_sar"],
                                        "worst_case_cost_sar": view["worst_case_cost_sar"],
                                        "margin_floor": view["margin_floor"]}}
                tx_id = self.store.add_transaction(member_id, "purchase", when, detail)
        return {"transaction": {"id": tx_id, "kind": "purchase", "created_at": iso(when), "detail": detail},
                "wallet": self.wallet(member_id)}

    def gift(self, member_id: str, tokens: int, at: Optional[datetime] = None) -> dict:
        if not isinstance(tokens, int) or not 1 <= tokens <= 500:
            raise BadRequest("invalid_amount", "الهدية بين 1 و500 توكن")
        with self.lock:
            self._member(member_id)
            card = self.card()
            when = at or self.now()
            with self.store.transaction():
                self._add_lot(member_id, "gift", tokens, True, when)
                detail = {"tokens": tokens,
                          "economics": {"worst_case_cost_sar": round(tokens * card.max_restricted_cpt(), 2)}}
                tx_id = self.store.add_transaction(member_id, "gift", when, detail)
        return {"transaction": {"id": tx_id, "kind": "gift", "created_at": iso(when), "detail": detail},
                "wallet": self.wallet(member_id)}

    # -- insights -----------------------------------------------------------------
    def insights(self, member_id: str) -> dict:
        with self.lock:
            member = self._member(member_id)
            card = self.card()
            plan = self._plan(member)
            today = self.now().date()
            proj = advisor.project(card, member, self.store.allowances(member_id), today)
            ctx = self._context(card, member)
            churn = advisor.churn_risk(card, member, plan, proj)
            cycle_tx = self.store.transactions(member_id, since=member["cycle_start"])
            return {
                "suggestions": advisor.suggestions(card, member, proj, ctx, today, churn),
                "churn": churn,
                "value": advisor.value_statement(card, plan, proj, cycle_tx),
                "projection": proj,
                "signals": member["signals"],
            }

    def ledger(self, member_id: Optional[str] = None, limit: int = 30) -> List[dict]:
        with self.lock:
            if member_id:
                self._member(member_id)
            names = {m["id"]: m["name"] for m in self.store.members()}
            rows = self.store.transactions(member_id, limit=limit)
        for r in rows:
            r["member_name"] = names.get(r["member_id"])
        return rows

    # -- provider ---------------------------------------------------------------------
    def overview(self) -> dict:
        with self.lock:
            card = self.card()
            txs = self.store.transactions(limit=5000)
            lots = self.store.all_live_lots(self.now())
            members = self.store.members()
        k = {"token_revenue_sar": 0.0, "tokens_sold": 0, "bonus_issued": 0, "gifts_issued": 0,
             "exchanges": 0, "customer_value_sar": 0.0, "fulfilment_cost_sar": 0.0, "spread_tokens": 0}
        for t in txs:
            d = t["detail"]
            if t["kind"] == "purchase":
                k["token_revenue_sar"] += d["price_sar"]
                k["tokens_sold"] += d["tokens"]
                k["bonus_issued"] += d["bonus"]
            elif t["kind"] == "gift":
                k["gifts_issued"] += d["tokens"]
            else:
                k["exchanges"] += 1
                if d["to"]["feature"] != TOKENS:
                    k["customer_value_sar"] += d["to"]["units"] * card.feature(d["to"]["feature"])["list_price"]
                k["fulfilment_cost_sar"] += d["economics"]["provider"]["fulfilment_cost_sar"]
                k["spread_tokens"] += d["tokens"]["spread"]
        outstanding = sum(l["tokens_remaining"] for l in lots)
        liability = sum(l["tokens_remaining"] * (card.max_restricted_cpt() if l["restricted"]
                                                  else card.max_cost_per_token) for l in lots)
        k.update({
            "customer_value_sar": round(k["customer_value_sar"], 2),
            "fulfilment_cost_sar": round(k["fulfilment_cost_sar"], 2),
            "value_to_cost": round(k["customer_value_sar"] / k["fulfilment_cost_sar"], 1)
            if k["fulfilment_cost_sar"] else None,
            "tokens_outstanding": outstanding,
            "liability_worst_case_sar": round(liability, 2),
        })
        roster = []
        for m in members:
            ins = self.insights(m["id"])
            w = self.wallet(m["id"])
            top = next((s for s in ins["suggestions"] if not s.get("provider_only")), None)
            roster.append({
                "id": m["id"], "name": m["name"], "tagline": m["tagline"], "plan": self._plan(m)["name"],
                "churn": ins["churn"], "value_multiple": ins["value"]["multiple"],
                "token_balance": w["tokens"]["balance"], "unified_balance": w["unified_balance"],
                "top_suggestion": top and {"headline": top["headline"], "body": top["body"]},
            })
        roster.sort(key=lambda r: -r["churn"]["score"])
        return {
            "kpis": k,
            "guard": {"face_value_sar": card.face_value, "max_cost_per_token_sar": card.max_cost_per_token,
                      "restricted_max_cpt_sar": card.max_restricted_cpt(),
                      "min_margin_per_paid_token": round(1 - card.max_cost_per_token / card.face_value, 3)},
            "plans": [self._plan_view(card, pid) for pid in config.PLANS],
            "members": roster,
            "ledger": self.ledger(limit=25),
        }

    def update_rate_card(self, body: dict) -> dict:
        current = self.card()
        features = copy.deepcopy([current.features[f] for f in current.order])
        edits = body.get("features") or {}
        if not isinstance(edits, dict):
            raise BadRequest("invalid_request", "features must be an object")
        for f in features:
            e = edits.get(f["id"]) or {}
            for key in ("list_price", "cost"):
                if key in e:
                    try:
                        f[key] = round(float(e[key]), 4)
                    except (TypeError, ValueError):
                        raise BadRequest("invalid_price", "سعر غير صالح", feature=f["id"])
        guard = body.get("max_cost_per_token", current.max_cost_per_token)
        try:
            card = RateCard(features, float(guard))
        except (RateCardError, TypeError, ValueError) as e:
            raise BadRequest("invalid_rate_card", str(e))
        with self.lock:
            self.store.put_setting("rate_card", {"features": features,
                                                 "max_cost_per_token": card.max_cost_per_token})
        return self.catalog()

    def reset(self) -> None:
        from .seed import seed
        with self.lock:
            with self.store.transaction():
                self.store.wipe()
                seed(self.store, self.now())
            seed_history(self)


def seed_history(service: "FlexiService") -> None:
    from .seed import history
    history(service)
