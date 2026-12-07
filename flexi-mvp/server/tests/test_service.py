import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime

from flexi.api import serve
from flexi.service import BadRequest, FlexiService, NotFound

NOW = datetime(2026, 12, 9, 10, 0, 0)


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.svc = FlexiService(":memory:", clock=lambda: NOW)

    def test_new_customer_gets_a_plan_sized_from_history(self):
        a = self.svc.account("reem")
        self.assertEqual(a["status"], "new")
        spec = a["sizing"]["spec"]
        self.assertEqual(spec, {"data_gb": 21, "local_min": 200, "intl_min": 0})
        self.assertEqual(a["sizing"]["quote"]["total"], 80.25)

    def test_subscribe_issues_first_invoice(self):
        spec = self.svc.account("reem")["sizing"]["spec"]
        out = self.svc.subscribe("reem", spec)
        inv = out["invoice"]
        self.assertEqual((inv["kind"], inv["total"], inv["cycle_no"]), ("subscription", 80.25, 1))
        self.assertEqual(out["account"]["status"], "active")
        self.assertEqual(out["account"]["subscription"]["cycle"]["day"], 1)
        with self.assertRaises(BadRequest):
            self.svc.subscribe("reem", spec)

    def test_stage_story_two_weeks_later_topup_then_resize(self):
        self.svc.subscribe("reem", self.svc.account("reem")["sizing"]["spec"])
        self.svc.advance(14)
        a = self.svc.account("reem")
        self.assertEqual(a["subscription"]["cycle"]["day"], 15)
        sg = a["suggestions"]["topup"]
        self.assertEqual((sg["resource"], sg["amount"], sg["quote_total"]), ("data_gb", 3, 12.5))
        out = self.svc.topup("reem", sg["spec"])
        self.assertEqual((out["invoice"]["kind"], out["invoice"]["total"]), ("topup", 12.5))
        data = next(r for r in out["account"]["subscription"]["resources"] if r["id"] == "data_gb")
        self.assertEqual(data["available"], 24)
        rs = out["account"]["suggestions"]["resize"]
        self.assertEqual((rs["kind"], rs["spec"]["data_gb"], rs["diff"]), ("grow", 24, 4.5))
        self.assertEqual(len(self.svc.invoices("reem")), 2)

    def test_unlimited_data_topup_lasts_until_renewal(self):
        self.svc.subscribe("reem", self.svc.account("reem")["sizing"]["spec"])
        self.svc.advance(14)
        a = self.svc.account("reem")
        self.assertEqual(a["subscription"]["unl_topup"], {"active": False, "price": 149.5, "days_left": 14})
        out = self.svc.topup("reem", {"data_gb": "unl"})
        self.assertEqual(out["invoice"]["total"], 154.5)
        sub = out["account"]["subscription"]
        self.assertTrue(sub["unl_topup"]["active"])
        self.assertTrue(sub["resources"][0]["unlimited"])
        with self.assertRaises(BadRequest):
            self.svc.topup("reem", {"data_gb": 1})
        self.svc.advance(13)  # she keeps using data past her 21 GB
        self.assertGreater(self.svc.account("reem")["subscription"]["resources"][0]["used"], 21)
        self.svc.advance(1)  # renewal: back to her own plan
        sub = self.svc.account("reem")["subscription"]
        self.assertEqual((sub["cycle"]["no"], sub["unl_topup"]["active"]), (2, False))
        self.assertEqual(sub["resources"][0]["available"], 21)

    def test_next_plan_applies_at_renewal_with_a_renewal_invoice(self):
        self.svc.subscribe("reem", {"data_gb": 21, "local_min": 200, "intl_min": 0})
        self.svc.set_next_plan("reem", {"data_gb": 24, "local_min": 200, "intl_min": 0})
        out = self.svc.advance(28)
        self.assertIn("reem", [r["member"] for r in out["renewals"]])
        sub = self.svc.account("reem")["subscription"]
        self.assertEqual((sub["cycle"]["no"], sub["spec"]["data_gb"], sub["next_spec"]), (2, 24, None))
        self.assertEqual(self.svc.invoices("reem")[0]["kind"], "renewal")
        self.assertEqual(sub["resources"][0]["used"], 0)

    def test_usage_never_exceeds_the_allowance(self):
        self.svc.subscribe("reem", {"data_gb": 1, "local_min": 0, "intl_min": 0})
        self.svc.advance(20)
        data = self.svc.account("reem")["subscription"]["resources"][0]
        self.assertEqual((data["used"], data["remaining"]), (1, 0))

    def test_khaled_is_nudged_before_his_international_minutes_run_out(self):
        a = self.svc.account("khaled")
        self.assertEqual(a["subscription"]["cycle"]["day"], 18)
        self.assertEqual(a["suggestions"]["topup"]["resource"], "intl_min")
        rs = a["suggestions"]["resize"]
        self.assertEqual(rs["spec"]["intl_min"], 225)
        self.assertEqual(a["subscription"]["quote"]["total"], 94.25)
        kinds = [i["kind"] for i in a["invoices"]]
        self.assertEqual(kinds.count("renewal"), 2)

    def test_unlimited_cannot_be_part_of_a_plan(self):
        with self.assertRaises(BadRequest):
            self.svc.subscribe("reem", {"data_gb": "unl", "local_min": 0, "intl_min": 0})
        self.assertEqual(self.svc.account("fahad")["subscription"]["quote"]["total"], 45.25)

    def test_failed_topup_changes_nothing(self):
        before = self.svc.account("khaled")
        with self.assertRaises(BadRequest):
            self.svc.topup("khaled", {"intl_min": 30})  # not a 25 step
        self.assertEqual(self.svc.account("khaled"), before)
        with self.assertRaises(BadRequest):
            self.svc.topup("reem", {"data_gb": 1})  # no plan yet

    def test_rate_card_update_reprices_and_validates(self):
        before = self.svc.quote_plan({"data_gb": 5, "local_min": 100, "intl_min": 0})["quote"]["total"]
        o = self.svc.update_rate_card({"values": {"flexi_fee": 9.2}})
        after = self.svc.quote_plan({"data_gb": 5, "local_min": 100, "intl_min": 0})["quote"]["total"]
        self.assertAlmostEqual(after - before, 3.45)
        self.assertEqual(o["unit_economics"]["flexi_fee"], 9.2)
        with self.assertRaises(BadRequest):
            self.svc.update_rate_card({"values": {"topup_data_unl": 1}})
        with self.assertRaises(BadRequest):
            self.svc.update_rate_card({"values": {"nope": 1}})

    def test_overview_economics_add_up(self):
        k = self.svc.overview()["kpis"]
        self.assertAlmostEqual(k["operator"] + k["platform"], k["collected"], places=2)
        self.assertAlmostEqual(k["plans"] + k["flexi_fees"] + k["topup_units"] + k["topup_fees"], k["collected"], places=2)
        self.assertAlmostEqual(k["collected"], sum(i["total"] for i in self.svc.invoices()), places=2)

    def test_reset_restores_seed(self):
        self.svc.subscribe("reem", {"data_gb": 5, "local_min": 0, "intl_min": 0})
        self.svc.advance(3)
        self.svc.reset()
        self.assertEqual(self.svc.account("reem")["status"], "new")
        self.assertEqual(self.svc.offset_days(), 0)
        with self.assertRaises(NotFound):
            self.svc.account("nobody")


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.svc = FlexiService(":memory:")
        ready = threading.Event()
        holder = {}

        def on_ready(httpd):
            holder["httpd"] = httpd
            ready.set()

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

    def test_quote_subscribe_and_invoice(self):
        self.call("POST", "/api/demo/reset")
        spec = {"data_gb": 10, "local_min": 100, "intl_min": 0}
        status, q = self.call("POST", "/api/quote", {"spec": spec})
        self.assertEqual((status, q["quote"]["total"]), (200, 61.75))
        status, out = self.call("POST", "/api/members/reem/subscribe", {"spec": spec})
        self.assertEqual(status, 200)
        status, inv = self.call("GET", "/api/invoices/" + out["invoice"]["number"])
        self.assertEqual((status, inv["total"]), (200, 61.75))

    def test_errors(self):
        status, err = self.call("POST", "/api/quote", {"spec": {"data_gb": 7, "local_min": 33}})
        self.assertEqual((status, err["error"]["code"]), (422, "invalid_plan"))
        status, _ = self.call("GET", "/api/members/nobody")
        self.assertEqual(status, 404)
        status, _ = self.call("DELETE", "/api/catalog")
        self.assertIn(status, (405, 501))
        status, _ = self.call("POST", "/api/demo/advance", {"days": 0})
        self.assertEqual(status, 422)

    def test_static_and_traversal(self):
        with urllib.request.urlopen(self.base + "/") as res:
            self.assertIn(b"<!DOCTYPE html>", res.read())
        with urllib.request.urlopen(self.base + "/../server/flexi.db") as res:
            self.assertIn(b"<!DOCTYPE html>", res.read())


if __name__ == "__main__":
    unittest.main()
