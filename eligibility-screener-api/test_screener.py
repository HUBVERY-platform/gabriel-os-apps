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
        req = Request(f"http://127.0.0.1:{self.port}/api/evaluate/batch", data=json.dumps({"orders":[{"order_id":"O1","items":[{"sku":"S1","category":"ambient","weight_kg":1,"volume_liters":2}]}]}).encode(), headers={"Content-Type":"application/json"}, method="POST")
        with urlopen(req) as resp:
            self.assertEqual(resp.status, 200)

if __name__ == "__main__":
    unittest.main()
