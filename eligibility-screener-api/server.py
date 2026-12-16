import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from screener import Order, OrderItem, evaluate_order

PORT = int(os.environ.get("PORT", "8002"))

def parse_order(d, default_id="ORD-UNKNOWN"):
    items = [OrderItem(str(i.get("sku", "")), str(i.get("category", "ambient")), float(i.get("weight_kg", 0.0)), float(i.get("volume_liters", 0.0)), bool(i.get("temp_validated", False))) for i in d.get("items", [])]
    return Order(str(d.get("order_id", default_id)), items, bool(d.get("urgent_small_basket", False)))

class Handler(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def do_GET(self):
        if self.path == "/api/health":
            return self._json(200, {"status": "ok"})
        if self.path in ("/", "/index.html"):
            sample = evaluate_order(Order("SAMPLE-01", [OrderItem("SNK-01", "ambient", 1.2, 3.0, True)], True)).to_dict()
            page = f"<!doctype html><html><head><meta charset='utf-8'><title>Eligibility Screener API</title><style>body{{background:#fff;color:#000;font-family:ui-sans-serif,sans-serif;padding:28px}}pre{{border:1.5px solid #000;background:#f7f7f7;padding:16px}}</style></head><body><h1>Eligibility Screener API</h1><p>POST /api/evaluate or /api/evaluate/batch</p><pre>{json.dumps(sample, indent=2)}</pre></body></html>"
            raw = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        self._json(404, {"error": "not_found"})
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        try:
            d = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            mw, mv = float(d.get("max_payload_kg", 5.0)), float(d.get("max_volume_liters", 18.0))
            if self.path == "/api/evaluate":
                return self._json(200, evaluate_order(parse_order(d), mw, mv).to_dict())
            if self.path == "/api/evaluate/batch":
                orders = d.get("orders", [])
                if not isinstance(orders, list):
                    raise ValueError("orders must be a list")
                decisions = [evaluate_order(parse_order(o, f"ORD-{i+1}"), mw, mv).to_dict() for i, o in enumerate(orders)]
                return self._json(200, {"decisions": decisions, "count": len(decisions)})
        except Exception as exc:
            return self._json(400, {"error": str(exc)})
        self._json(404, {"error": "not_found"})
    def log_message(self, *args):
        return

def create_server(port=0):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)

if __name__ == "__main__":
    print(f"Eligibility Screener API on http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
