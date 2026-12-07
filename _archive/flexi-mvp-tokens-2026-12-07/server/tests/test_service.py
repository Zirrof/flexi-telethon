import json
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta

from flexi.api import serve
from flexi.service import BadRequest, FlexiService

NOW = datetime(2026, 12, 9, 10, 0, 0)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock(NOW)
        self.svc = FlexiService(":memory:", clock=self.clock)

    def test_swap_updates_allowances_wallet_and_ledger(self):
        before = self.svc.wallet("khaled")
        out = self.svc.exchange("khaled", {"from": "local_min", "amount": 175, "to": "intl_min", "to_units": 25})
        after = out["wallet"]
        f = {x["feature"]: x for x in after["features"]}
        b = {x["feature"]: x for x in before["features"]}
        self.assertAlmostEqual(f["local_min"]["remaining"], b["local_min"]["remaining"] - 175)
        self.assertAlmostEqual(f["intl_min"]["remaining"], b["intl_min"]["remaining"] + 25)
        self.assertEqual(after["cap"]["used"], before["cap"]["used"] + 175)
        self.assertEqual(self.svc.ledger("khaled")[0]["kind"], "swap")

    def test_spend_draws_soonest_expiring_eligible_lot_first(self):
        # Noura: 50 from an earlier swap (20 days left) + a 10 gift (expires in 9 days, restricted)
        out = self.svc.exchange("noura", {"from": "tokens", "to": "voucher", "to_units": 1})
        draws = out["transaction"]["detail"]["draws"]
        self.assertEqual(draws[0]["source"], "gift")
        self.assertEqual(sum(d["tokens"] for d in draws), 40)

    def test_bonus_skipped_for_costly_destination(self):
        out = self.svc.exchange("noura", {"from": "streaming", "amount": 1, "to": "roaming", "to_units": 1})
        sources = {d["source"] for d in out["transaction"]["detail"]["draws"]}
        self.assertEqual(sources, {"conversion"})

    def test_failed_exchange_changes_nothing(self):
        before = self.svc.wallet("noura")
        with self.assertRaises(BadRequest):
            self.svc.exchange("noura", {"from": "tokens", "to": "roaming", "to_units": 5})
        self.assertEqual(self.svc.wallet("noura"), before)

    def test_purchase_adds_paid_and_bonus_lots(self):
        out = self.svc.purchase("fahad", "p400")
        t = out["wallet"]["tokens"]
        self.assertEqual(t["balance"], 500)
        self.assertEqual(t["restricted"], 100)

    def test_expired_lots_are_not_spendable(self):
        self.clock.now = NOW + timedelta(days=10)  # Noura's gift lot has expired
        self.assertEqual(self.svc.wallet("noura")["tokens"]["balance"], 50)

    def test_insights_tell_the_stage_stories(self):
        noura = self.svc.insights("noura")["suggestions"][0]
        self.assertEqual((noura["action"]["from"], noura["action"]["to"]), ("streaming", "roaming"))
        khaled = self.svc.insights("khaled")["suggestions"][0]
        self.assertEqual((khaled["action"]["from"], khaled["action"]["to"]), ("local_min", "intl_min"))
        fahad = self.svc.insights("fahad")
        self.assertEqual(fahad["churn"]["level"], "high")
        self.assertIn("retention", [s["kind"] for s in fahad["suggestions"]])

    def test_customer_facing_text_never_mentions_tokens(self):
        # Tokens are the provider's internal unit. Anything a customer can read
        # (suggestions shown on the phone) must speak features and local minutes.
        for m in self.svc.members():
            for sg in self.svc.insights(m["id"])["suggestions"]:
                if sg.get("provider_only"):
                    continue
                text = " ".join([sg["headline"], sg["body"]] + sg["reasons"])
                self.assertNotIn("توكن", text, (m["id"], text))

    def test_wallet_rows_flag_features_added_by_swap(self):
        out = self.svc.exchange("noura", {"from": "streaming", "amount": 1, "to": "roaming", "to_units": 1})
        rows = {r["feature"]: r for r in out["wallet"]["features"]}
        self.assertEqual(rows["roaming"]["added"], 1)
        self.assertEqual(rows["local_min"]["added"], 0)

    def test_suggested_actions_execute(self):
        for mid in ("noura", "khaled", "fahad"):
            for s in self.svc.insights(mid)["suggestions"]:
                if s["action"]["type"] == "exchange":
                    a = s["action"]
                    self.svc.exchange(mid, {"from": a["from"], "amount": a["amount"], "to": a["to"],
                                            "to_units": a["to_units"]})

    def test_rate_card_update_reprices_and_validates(self):
        cat = self.svc.update_rate_card({"features": {"intl_min": {"cost": 0.9}}})
        intl = next(f for f in cat["features"] if f["id"] == "intl_min")
        self.assertEqual(intl["rate"]["sell"], 15)  # 0.9 / 0.06
        with self.assertRaises(BadRequest):
            self.svc.update_rate_card({"max_cost_per_token": 0.001})

    def test_reset_restores_seed(self):
        self.svc.purchase("fahad", "p100")
        self.svc.reset()
        self.assertEqual(self.svc.wallet("fahad")["tokens"]["balance"], 0)


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.svc = FlexiService(":memory:")
        ready = threading.Event()
        holder = {}

        def on_ready(httpd):
            holder["httpd"] = httpd
            ready.set()

        import os
        web = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "web")
        cls.thread = threading.Thread(target=serve, args=(cls.svc, web, "127.0.0.1", 0, on_ready), daemon=True)
        cls.thread.start()
        ready.wait(5)
        cls.httpd = holder["httpd"]
        cls.base = "http://127.0.0.1:%d" % cls.httpd.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_catalog_and_matrix(self):
        status, cat = self.call("GET", "/api/catalog")
        self.assertEqual(status, 200)
        self.assertEqual(cat["features"][0]["rate"]["sell"], 1)
        status, m = self.call("GET", "/api/matrix")
        self.assertEqual(m["rows"]["intl_min"]["local_min"]["mid"], 6.0)

    def test_quote_and_errors(self):
        status, q = self.call("POST", "/api/members/khaled/quote",
                              {"from": "local_min", "amount": 70, "to": "intl_min"})
        self.assertEqual((status, q["to"]["units"]), (200, 10))
        status, err = self.call("POST", "/api/members/khaled/quote",
                                {"from": "local_min", "amount": 99999, "to": "intl_min"})
        self.assertEqual((status, err["error"]["code"]), (422, "insufficient_allowance"))
        status, _ = self.call("GET", "/api/members/nobody")
        self.assertEqual(status, 404)
        status, _ = self.call("DELETE", "/api/catalog")
        self.assertIn(status, (405, 501))

    def test_static_and_traversal(self):
        with urllib.request.urlopen(self.base + "/") as res:
            self.assertIn(b"<!DOCTYPE html>", res.read())
        with urllib.request.urlopen(self.base + "/../server/flexi.db") as res:
            self.assertIn(b"<!DOCTYPE html>", res.read())


if __name__ == "__main__":
    unittest.main()
