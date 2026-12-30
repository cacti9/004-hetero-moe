#!/usr/bin/env python3
"""Loopback-only Basalt-shaped SSE fixture; does not run inference."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time

from bench import PATH


class MockServer(ThreadingHTTPServer):
    request_queue_size = 16

    def __init__(self, port=0, *, modes=(), widths=()):
        self.modes = modes
        self.gates = []
        for width in widths:
            self.gates.extend([threading.Barrier(width)] * width)
        self.received = []
        self.lock = threading.Lock()
        super().__init__(("127.0.0.1", port), MockHandler)

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.server_port}"


class MockHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with self.server.lock:
            index = len(self.server.received)
            self.server.received.append((self.path, self.headers["X-Client-Request-Id"], request))
        mode = self.server.modes[index] if index < len(self.server.modes) else "ok"
        if (self.path != PATH or request.get("stream") is not True or request.get("n") != 1
                or request.get("stream_options") != {"include_usage": True}):
            self.send_error(400)
            return
        if index < len(self.server.gates):
            try:
                self.server.gates[index].wait(timeout=4)  # all requests must arrive before any reply
            except threading.BrokenBarrierError:
                self.send_error(503, "expected concurrent arrivals")
                return
        if mode == "http_error":
            self.send_error(503)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json" if mode == "wrong_type" else "text/event-stream; charset=utf-8")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        def write(data):
            self.wfile.write(data)
            self.wfile.flush()

        cid = f"chatcmpl-mock-{index}"

        def chunk(delta=None, finish=None, **kwargs):
            return {"id": cid, "object": "chat.completion.chunk", "created": 0, "model": request["model"],
                    "choices": [] if delta is None else [{"index": 0, "delta": delta, "finish_reason": finish}],
                    **kwargs}

        def emit(obj):
            write(b"data: " + json.dumps(obj, ensure_ascii=False).encode() + b"\n\n")

        try:
            if mode == "wrong_type":
                return
            if mode == "error_event":
                emit({"error": {"message": "mock generation failed"}})
                write(b"data: [DONE]\n\n")
                return
            if mode == "invalid_json":
                write(b"data: {broken}\n\n")
                return
            if mode == "idle":
                time.sleep(0.25)
                return
            if mode == "drip":
                for _ in range(80):
                    write(b": keep-alive\n\n")
                    time.sleep(0.02)
                return
            emit(chunk({"role": "assistant", "content": ""}))
            write(b": keep-alive\r\n\r\n")
            emit(chunk({}))
            emit(chunk({"reasoning_content": "", "content": None}))
            time.sleep(0.015)
            if mode != "no_text":
                # One event, multiple data lines, CRLF and multibyte text; not a token count.
                data = json.dumps(chunk({"reasoning_content": " café λ explore several options"}), ensure_ascii=False)
                left, right = data.split(",", 1)
                encoded = f"data: {left},\r\ndata: {right}\r\n\r\n".encode()
                pivot = encoded.index(b"\xc3") + 1
                write(encoded[:pivot])
                write(encoded[pivot:])
                time.sleep(0.015)
                if mode != "reasoning_only":
                    emit(chunk({"content": "def solution(items): return sorted(items)"}))
            n = request["max_tokens"] - (mode == "short") + (mode == "over_cap")
            cached = 2 if mode == "cached" else 0
            timings = None if mode == "no_timings" else {
                "cache_n": cached + (mode == "cache_mismatch"), "predicted_n": n,
                "predicted_ms": 0.0 if mode == "zero_decode_time" else 32.0,
            }
            emit(chunk({}, "stop" if mode == "short" else "length", usage=None, timings=timings))
            usage = {"prompt_tokens": 57, "completion_tokens": n, "total_tokens": 57 + n,
                     "prompt_tokens_details": {"cached_tokens": cached},
                     "completion_tokens_details": {"reasoning_tokens": min(5, n)}}
            if mode == "bad_usage":
                usage["total_tokens"] += 1
            if mode == "missing_cache":
                del usage["prompt_tokens_details"]
            if mode != "no_usage":
                emit(chunk(usage=usage))
            if mode == "duplicate_usage":
                emit(chunk(usage=usage))
            if mode == "truncated":
                write(b"data: [DONE]\n")
            elif mode != "no_done":
                write(b"data: [DONE]\n\n")
        except OSError:
            pass  # negative fixtures intentionally close the client side


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18080)
    args = parser.parse_args()
    with MockServer(args.port) as server:
        print(f"Mock fixture: {server.origin}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
