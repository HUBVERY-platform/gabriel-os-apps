import json, threading, unittest
from urllib.request import Request, urlopen
import screener as sc
import server as srv_mod

class TestScreener(unittest.TestCase):
    def setUp(self):
        self.srv = srv_mod.create_server(0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
    def test_rules_and_batch(self):
        self.assertEqual(sc.evaluate_order(sc.Order("1", [sc.OrderItem("A", "ambient", 1.0, 2.0)], True)).route_lane, "autonomous_candidate")
        self.assertEqual(sc.evaluate_order(sc.Order("2", [sc.OrderItem("B", "refrigerated", 1.0, 2.0, False)])).route_lane, "gated_validation_required")
        haz = sc.evaluate_order(sc.Order("3", [sc.OrderItem("H1", "hazmat", 1.0, 2.0, False, False)]))
        self.assertEqual(haz.route_lane, "ground_fallback")
        self.assertTrue(any("hazmat_restricted" in r for r in haz.reasons))
        req = Request(f"http://127.0.0.1:{self.port}/api/evaluate/batch", data=json.dumps({"org_id":"hubvery","corridor_id":"jax-corridor-1","asset_class":"autonomous_drone","max_payload_kg":7.0,"rule_version":"rules-v1.1.0","orders":[{"order_id":"O1","urgent_small_basket":True,"items":[{"sku":"S1","category":"ambient","weight_kg":6.2,"volume_liters":2}]}]}).encode(), headers={"Content-Type":"application/json"}, method="POST")
        with urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.read().decode())
            self.assertEqual(body["decisions"][0]["rule_version"], "rules-v1.1.0")
            self.assertEqual(body["decisions"][0]["route_lane"], "autonomous_candidate")
    def test_corridor_profiles_csv_and_ui(self):
        req_jax2 = Request(f"http://127.0.0.1:{self.port}/api/evaluate", data=json.dumps({"order_id":"P1","corridor_id":"corridor-jax-2","urgent_small_basket":True,"items":[{"sku":"S1","category":"ambient","weight_kg":4.8,"volume_liters":3.0,"temp_validated":True}]}).encode(), headers={"Content-Type":"application/json"}, method="POST")
        with urlopen(req_jax2) as resp:
            d = json.loads(resp.read().decode())
            self.assertEqual(d["max_payload_kg"], 4.5)
            self.assertEqual(d["route_lane"], "ground_fallback")
        req_sav1 = Request(f"http://127.0.0.1:{self.port}/api/evaluate", data=json.dumps({"order_id":"P2","corridor_id":"corridor-sav-1","urgent_small_basket":False,"items":[{"sku":"S2","category":"ambient","weight_kg":7.5,"volume_liters":10.0,"temp_validated":True}]}).encode(), headers={"Content-Type":"application/json"}, method="POST")
        with urlopen(req_sav1) as resp:
            d = json.loads(resp.read().decode())
            self.assertEqual(d["max_payload_kg"], 8.0)
            self.assertEqual(d["asset_class"], "hybrid_cell")
            self.assertEqual(d["route_lane"], "autonomous_candidate")
        csv_payload = "order_id,urgent_small_basket,sku,category,weight_kg,volume_liters,temp_validated,hazmat_approved\nCSV-1,true,SKU-1,ambient,1.5,3.0,true,false\nCSV-2,true,SKU-2,hazmat,1.0,1.5,true,false\n"
        req = Request(f"http://127.0.0.1:{self.port}/api/evaluate/csv", data=csv_payload.encode(), headers={"Content-Type":"text/csv"}, method="POST")
        with urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.read().decode())
            self.assertEqual(body["count"], 2)
            self.assertEqual(body["decisions"][0]["route_lane"], "autonomous_candidate")
            self.assertEqual(body["decisions"][1]["route_lane"], "ground_fallback")
        with urlopen(f"http://127.0.0.1:{self.port}/") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("Order Lane &amp; CSV Batch Screener", resp.read().decode())

if __name__ == "__main__":
    unittest.main()
