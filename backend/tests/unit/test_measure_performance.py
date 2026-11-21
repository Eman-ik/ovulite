"""The performance measurement checked against answers known in advance (Phase 2 step 33; CLAUDE.md's rule for a
measurement script just written): its percentile on lists whose percentiles are known, its timing against a server
that answers in a known time, and a refused or failed request counted as not in time."""
import importlib.util
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("measure_performance", ROOT / "scripts" / "measure_performance.py")
measure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure)


class Slow(BaseHTTPRequestHandler):
    def do_GET(self):
        time.sleep(0.3 if self.path == "/slow" else 0)
        self.send_response(500 if self.path == "/broken" else 200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


def test_the_percentile_is_the_nearest_rank():
    assert measure.percentile(list(range(1, 101)), 0.95) == 95
    assert measure.percentile([5.0], 0.95) == 5.0
    assert measure.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.95) == 10
    assert measure.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.5) == 5


def test_a_request_is_timed_from_sending_to_the_last_byte_and_a_failure_is_never_in_time():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        rec = measure.Recorder()
        with httpx.Client(base_url=f"http://127.0.0.1:{server.server_address[1]}") as http:
            for _ in range(3):
                rec.timed(http, "PER-1", "slow", "GET", "/slow")
            rec.timed(http, "PER-1", "fast", "GET", "/fast")
            rec.timed(http, "PER-1", "broken", "GET", "/broken")
        slow = [r[3] for r in rec.rows if r[1] == "slow"]
        assert all(0.29 <= s < 0.6 for s in slow), slow
        summary = measure.summarise(rec.rows, measure.datetime.now(), 1, 1, 1, 1)["categories"]["PER-1"]
        assert summary["n"] == 5 and summary["failed"] == 1 and summary["within_limit"] == 4
        assert summary["share_within"] == 0.8 and summary["meets"] is False  # 4 of 5 is under 95%
    finally:
        server.shutdown()
