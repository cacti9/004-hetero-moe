import contextlib
import io
import json
import threading
import time
import unittest

import bench
from mock_server import MockServer


@contextlib.contextmanager
def fixture(**kwargs):
    with MockServer(**kwargs) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def run(server, *options):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = bench.main(["--endpoint", server.origin, "--output", "-", "--run-id", "fixture",
                           "--rounds", "1", *options])
    return code, [json.loads(line) for line in out.getvalue().splitlines()], err.getvalue()


def kinds(rows, kind):
    return [row for row in rows if row["kind"] == kind]


class BenchmarkTest(unittest.TestCase):
    def test_full_sweep_and_usage_based_metrics(self):
        widths = (1, 2, 4, 8) * 2
        with fixture(widths=widths) as server:
            code, records, stderr = run(server, "--rounds", "2")
            received = list(server.received)
        self.assertEqual((code, stderr), (0, ""))
        self.assertEqual([r["concurrency"] for r in kinds(records, "group")], list(widths))
        streams = kinds(records, "stream")
        self.assertEqual(len(streams), 30)
        self.assertEqual(len({req[1] for req in received}), 30)
        self.assertEqual(len({req[2]["messages"][0]["content"] for req in received}), 30)
        by_nonce = {req[1]: req[2] for req in received}
        for r in streams:
            self.assertEqual(r["request"], by_nonce[r["client_request_id"]])
            self.assertEqual(r["request"]["max_tokens"], 64)
            self.assertTrue(r["request"]["messages"][0]["content"].startswith(r["client_request_id"] + "\n"))
            self.assertNotIn("session_id", r["request"])
            self.assertEqual(r["first_text_channels"], ["reasoning_content"])
            self.assertLessEqual(r["release_ns"], r["start_ns"])
            self.assertLess(r["headers_ns"], r["first_text_ns"])
            self.assertLess(r["first_text_ns"], r["first_content_ns"])
            self.assertLessEqual(r["last_text_ns"], r["finish_ns"])
            self.assertLess(r["finish_ns"], r["usage_ns"])
            self.assertLess(r["usage_ns"], r["done_ns"])
            self.assertAlmostEqual(r["ttft_s"], (r["first_text_ns"] - r["start_ns"]) / 1e9)
            self.assertAlmostEqual(r["server_decode_tokens_per_s"], 64 / 0.032)
            self.assertAlmostEqual(r["client_post_ttft_tokens_per_s_proxy"], 64 / r["client_post_ttft_s"])
        for g in kinds(records, "group"):
            self.assertEqual(g["completion_tokens"], g["concurrency"] * 64)
            self.assertEqual(g["cached_tokens"], 0)
            self.assertAlmostEqual(g["group_tokens_per_s"], g["completion_tokens"] / g["makespan_s"])
            related = [r for r in streams if (r["round"], r["concurrency"]) == (g["round"], g["concurrency"])]
            self.assertTrue(all(r["release_ns"] == g["release_ns"] for r in related))
            starts = [r["start_ns"] for r in related]
            self.assertAlmostEqual(g["launch_skew_s"], (max(starts) - min(starts)) / 1e9)
            self.assertEqual(g["last_done_ns"], max(r["done_ns"] for r in related))
        self.assertTrue(all(s["valid_rounds"] == 2 for s in kinds(records, "summary")))
        with fixture() as server:
            _, again, _ = run(server, "--concurrency", "1")
        self.assertEqual(kinds(again, "stream")[0]["request"], streams[0]["request"])

    def test_protocol_and_workload_failures(self):
        cases = {
            "http_error": "HTTP status 503", "wrong_type": "text/event-stream", "error_event": "SSE error",
            "no_usage": "missing finish or terminal usage", "bad_usage": "total_tokens",
            "missing_cache": "cache accounting", "duplicate_usage": "unexpected usage-only chunk",
            "truncated": "truncated SSE event", "no_done": "before [DONE]", "no_text": "no visible content",
            "cached": "cached_tokens=2", "short": "short completion", "no_timings": "engine cache accounting",
            "cache_mismatch": "disagree about cached tokens", "over_cap": "exceeds requested cap",
            "invalid_json": "Expecting property name",
        }
        for mode, message in cases.items():
            with self.subTest(mode=mode), fixture(modes=(mode,)) as server:
                code, rows, stderr = run(server, "--concurrency", "1")
                self.assertEqual(code, 1)
                self.assertIn("failed validation", stderr)
                self.assertIn(message, kinds(rows, "stream")[0]["error"])
                self.assertIsNone(kinds(rows, "group")[0]["group_tokens_per_s"])
                self.assertIsNone(kinds(rows, "summary")[0]["pooled_group_tokens_per_s"])

    def test_partial_group_is_not_published_as_throughput(self):
        with fixture(modes=("ok", "no_usage"), widths=(2,)) as server:
            code, rows, _ = run(server, "--concurrency", "2")
        self.assertEqual(code, 1)
        self.assertEqual(kinds(rows, "group")[0]["valid_streams"], 1)
        self.assertIsNone(kinds(rows, "group")[0]["completion_tokens"])

    def test_opt_ins_reasoning_only_and_optional_server_timing(self):
        modes = ("short", "cached", "reasoning_only", "zero_decode_time")
        with fixture(modes=modes) as server:
            code, rows, _ = run(server, "--concurrency", "1", "--rounds", "4", "--max-tokens", "12",
                                "--allow-short", "--max-cached-tokens", "2")
        self.assertEqual(code, 0)
        short, cached, reasoning, no_timing = kinds(rows, "stream")
        self.assertEqual(short["usage"]["completion_tokens"], 11)
        self.assertEqual(short["server_decode_tokens_per_s"], 11 / 0.032)
        self.assertEqual(kinds(rows, "group")[1]["cached_tokens"], 2)
        self.assertNotIn("first_content_ns", reasoning)
        self.assertIsNone(no_timing["server_decode_tokens_per_s"])
        self.assertIsNotNone(no_timing["client_post_ttft_tokens_per_s_proxy"])

    def test_idle_and_absolute_timeout(self):
        for mode in ("idle", "drip"):
            with self.subTest(mode=mode), fixture(modes=(mode,)) as server:
                start = time.monotonic()
                code, rows, _ = run(server, "--concurrency", "1", "--timeout", "0.4", "--idle-timeout", "0.15")
                elapsed = time.monotonic() - start
                self.assertEqual(code, 1)
                failure = kinds(rows, "stream")[0]
                self.assertEqual(failure["error_type"], "TimeoutError")
                self.assertEqual("deadline" in failure["error"], mode == "drip")
                self.assertLess(elapsed, 1.5)

    def test_endpoint_is_loopback_http_only(self):
        self.assertEqual(bench.endpoint("http://localhost:8080"), ("127.0.0.1", 8080))
        self.assertEqual(bench.endpoint("http://[::1]:8080"), ("::1", 8080))
        for url in ("http://example.com", "http://0.0.0.0:42", "https://127.0.0.1",
                    "http://user@127.0.0.1", "http://127.0.0.1:0", "http://127.0.0.1/v1"):
            with self.subTest(url=url), self.assertRaises(bench.argparse.ArgumentTypeError):
                bench.endpoint(url)


if __name__ == "__main__":
    unittest.main()
