import json, os, tempfile, threading, unittest
from urllib.request import Request, urlopen
import app as app_mod

class TestSignupApp(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        app_mod.DATA_FILE = os.path.join(self.td.name, "signups.json")
        self.srv = app_mod.create_server(0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.td.cleanup()
    def test_create_and_patch(self):
        req = Request(f"http://127.0.0.1:{self.port}/api/signups", data=json.dumps({"company":"Test Hub","weekly_workflows":3200,"exception_rate_pct":10,"cost_per_issue_usd":5,"ready_pilot":True,"commit_milestone":True}).encode(), headers={"Content-Type":"application/json"}, method="POST")
        with urlopen(req) as resp:
            self.assertEqual(resp.status, 201)
            sgn = json.loads(resp.read().decode())["signup"]
            self.assertEqual(sgn["incentive_id"], "rate-lock")
        preq = Request(f"http://127.0.0.1:{self.port}/api/signups/{sgn['id']}", data=json.dumps({"funnel_stage":"paid_conversion"}).encode(), headers={"Content-Type":"application/json"}, method="PATCH")
        with urlopen(preq) as resp:
            self.assertEqual(resp.status, 200)

if __name__ == "__main__":
    unittest.main()
