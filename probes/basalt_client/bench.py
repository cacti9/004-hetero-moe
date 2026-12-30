#!/usr/bin/env python3
"""Concurrent client-side benchmark of stock Basalt chat SSE (stdlib only)."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import ipaddress
import json
import math
import os
import re
import socket
import sys
import threading
import time
from urllib.parse import urlsplit
import uuid

PATH = "/v1/chat/completions"
WIDTHS = (1, 2, 4, 8)
PROMPT_VERSION = 1
LIMIT = 1 << 20  # bytes per SSE line and per data event
TASKS = (
    "Write a Python function that merges touching and overlapping half-open intervals. Include type hints and table-driven tests for unsorted input, duplicates, and empty input.",
    "Write a Python function that topologically sorts named jobs from a dependency mapping. Include type hints, deterministic tie-breaking, and table-driven tests for cycles and missing jobs.",
    "Write a Python function that returns the smallest window in a list containing every required label, counting repeated requirements. Include type hints and table-driven tests for ties and absent labels.",
    "Write a Python function that converts a list of timestamped counter changes into nonoverlapping intervals of constant value. Include type hints and table-driven tests for ties and empty input.",
)
CLOCK = time.perf_counter_ns


class ProtocolError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ProtocolError(message)


def endpoint(value):
    try:
        url = urlsplit(value)
        host = "127.0.0.1" if url.hostname == "localhost" else url.hostname
        address = ipaddress.ip_address(host)
        if (url.scheme != "http" or not address.is_loopback or url.username is not None
                or url.path not in ("", "/") or url.query or url.fragment
                or url.port == 0):
            raise ValueError
        return str(address), url.port or 80
    except ValueError:
        raise argparse.ArgumentTypeError("expected an HTTP loopback origin, e.g. http://127.0.0.1:8080") from None


def payload(args, width, round_no, slot):
    key = f"{PROMPT_VERSION}:{args.run_id}:{args.seed}:{width}:{round_no}:{slot}"
    nonce = hashlib.sha256(key.encode()).hexdigest()[:24]
    task = TASKS[(args.seed + round_no - 1) % len(TASKS)]
    prompt = (f"{nonce}\nSynthetic coding exercise; use the first line only as a case ID.\n"
              f"{task}\nProvide the implementation followed by the tests; do not summarize.")
    return nonce, {"model": args.model, "messages": [{"role": "user", "content": prompt}],
                   "n": 1, "stream": True, "stream_options": {"include_usage": True},
                   "temperature": 0, "max_tokens": args.max_tokens}


def sse(response, deadline):
    """Yield (data, arrival clock) on blank-line dispatch; never dispatch truncated frames."""
    data, size = [], 0
    while True:
        line = response.readline(LIMIT + 1)
        now = CLOCK()
        if now >= deadline:
            raise TimeoutError("total stream deadline exceeded")
        if not line:
            if data:
                raise ProtocolError("truncated SSE event")
            return
        require(len(line) <= LIMIT, "oversized SSE line")
        require(line.endswith(b"\n"), "unterminated SSE line")
        line = line[:-1].removesuffix(b"\r")
        if not line:
            if data:
                yield b"\n".join(data).decode("utf-8"), now
            data, size = [], 0
        else:
            field, _, value = line.partition(b":")
            if field == b"data":
                value = value.removeprefix(b" ")
                size += len(value) + 1
                require(size <= LIMIT, "oversized SSE event")
                data.append(value)


def token_count(obj, key, minimum=0):
    n = obj.get(key)
    require(type(n) is int and n >= minimum, f"invalid or missing {key}")
    return n


def check_usage(usage, timing, args):
    prompt = token_count(usage, "prompt_tokens", 1)
    completion = token_count(usage, "completion_tokens", 1)
    require(token_count(usage, "total_tokens") == prompt + completion, "inconsistent total_tokens")
    details = usage.get("prompt_tokens_details")
    require(isinstance(details, dict), "missing cache accounting")
    cached = token_count(details, "cached_tokens")
    require(cached < prompt and cached <= args.max_cached_tokens,
            f"cached_tokens={cached} exceeds cache allowance")
    # Pinned Basalt substitutes zero in usage when engine timings are unavailable.
    require(isinstance(timing, dict) and type(timing.get("cache_n")) is int,
            "missing engine cache accounting (finish timings.cache_n)")
    require(timing["cache_n"] == cached, "usage and finish timings disagree about cached tokens")
    if (details := usage.get("completion_tokens_details")) is not None:
        require(isinstance(details, dict) and token_count(details, "reasoning_tokens") <= completion,
                "invalid reasoning token accounting")
    require(completion <= args.max_tokens, "completion_tokens exceeds requested cap")
    require(args.allow_short or completion == args.max_tokens,
            f"short completion: {completion} of {args.max_tokens} tokens")


def consume(response, deadline, row, args):
    for data, observed in sse(response, deadline):
        if data == "[DONE]":
            row["done_ns"] = observed
            break
        if not data:  # empty SSE data can be a keepalive
            continue
        obj = json.loads(data, parse_constant=reject_constant, parse_float=finite_float)
        require(isinstance(obj, dict), "SSE data is not an object")
        if "error" in obj:
            raise ProtocolError(f"server sent SSE error: {str(obj['error'])[:250]}")
        chunk_id = obj.get("id")
        require(obj.get("object") == "chat.completion.chunk" and isinstance(chunk_id, str) and chunk_id,
                "invalid chat completion chunk")
        model = obj.get("model")
        require(isinstance(model, str) and model, "missing response model")
        require(row.setdefault("response_id", chunk_id) == chunk_id, "response id changed within stream")
        require(row.setdefault("response_model", model) == model, "model changed within stream")
        choices = obj.get("choices")
        require(isinstance(choices, list), "missing choices")
        if not choices:
            require("finish_ns" in row and "usage" not in row and isinstance(obj.get("usage"), dict),
                    "unexpected usage-only chunk")
            row.update(usage=obj["usage"], usage_ns=observed)
            continue
        require("finish_ns" not in row and len(choices) == 1 and isinstance(choices[0], dict)
                and obj.get("usage") is None, "expected one choice before terminal usage")
        choice = choices[0]
        require(type(choice.get("index")) is int and choice["index"] == 0, "expected choice index 0")
        delta = choice.get("delta")
        require(isinstance(delta, dict) and not delta.get("tool_calls"), "unexpected chat delta")
        channels = []
        for key in ("reasoning_content", "content"):
            value = delta.get(key)
            require(value is None or isinstance(value, str), f"invalid {key} delta")
            if value:  # whitespace is generated text too
                channels.append(key)
                row.setdefault(f"first_{key}_ns", observed)
        if channels:
            row.setdefault("first_text_ns", observed)
            row.setdefault("first_text_channels", channels)
            row["last_text_ns"] = observed
        if (finish := choice.get("finish_reason")) is not None:
            row.update(finish_reason=finish, finish_ns=observed, server_timings=obj.get("timings"))
            require(finish in ("stop", "length"), "unexpected finish_reason")
    require("done_ns" in row, "stream ended before [DONE]")
    require("finish_ns" in row and "usage" in row, "missing finish or terminal usage")
    require("first_text_ns" in row, "stream produced no visible content or reasoning")
    check_usage(row["usage"], row["server_timings"], args)


def reject_constant(value):
    raise ProtocolError(f"non-JSON numeric constant: {value}")


def finite_float(value):
    number = float(value)
    require(math.isfinite(number), "out-of-range JSON float")
    return number


def stop_socket(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass  # already closed by peer or normal cleanup


def seconds_between(start, end):
    return (end - start) / 1e9


def rate(tokens, seconds):
    result = tokens / seconds if seconds > 0 else 0.0
    return result if result > 0 and math.isfinite(result) else None


def stream(args, ready, group, round_no, width, slot):
    nonce, body = payload(args, width, round_no, slot)
    wire = json.dumps(body, separators=(",", ":")).encode()
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream",
               "Connection": "close", "X-Client-Request-Id": nonce}
    if args.api_key:
        headers["Authorization"] = f"Bearer {args.api_key}"
    host, port = args.endpoint
    row = {"kind": "stream", "round": round_no, "concurrency": width, "slot": slot,
           "client_request_id": nonce, "request": body, "ok": False}
    conn = timer = None
    try:
        ready.wait(timeout=args.timeout)
        row.update(release_ns=group["release_ns"], start_ns=CLOCK())
        deadline = row["start_ns"] + int(args.timeout * 1e9)
        conn = http.client.HTTPConnection(host, port, timeout=min(args.timeout, args.idle_timeout))
        conn.connect()  # numeric loopback only; per-socket timeout also bounds connect
        timer = threading.Timer(max(0.0, seconds_between(CLOCK(), deadline)), stop_socket, (conn.sock,))
        timer.daemon = True
        timer.start()  # bounds buffered reads even if bytes/heartbeats keep the idle timer alive
        conn.request("POST", PATH, body=wire, headers=headers)
        with conn.getresponse() as response:
            row.update(headers_ns=CLOCK(), http_status=response.status)
            require(row["headers_ns"] < deadline, "total stream deadline exceeded")
            require(response.status == 200, f"HTTP status {response.status}")
            content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
            require(content_type == "text/event-stream", f"expected text/event-stream, got {content_type!r}")
            consume(response, deadline, row, args)
        row["ttft_s"] = seconds_between(row["start_ns"], row["first_text_ns"])
        row["e2e_s"] = seconds_between(row["start_ns"], row["done_ns"])
        tokens = row["usage"]["completion_tokens"]
        row["client_post_ttft_s"] = seconds_between(row["first_text_ns"], row["finish_ns"])
        row["client_post_ttft_tokens_per_s_proxy"] = rate(tokens, row["client_post_ttft_s"])
        timing = row["server_timings"]
        decode_ms = timing.get("predicted_ms") if isinstance(timing, dict) else None
        row["server_decode_tokens_per_s"] = (
            rate(tokens, decode_ms / 1000) if type(decode_ms) in (int, float)
            and 0.0 < decode_ms <= sys.float_info.max
            and type(timing.get("predicted_n")) is int and timing["predicted_n"] == tokens else None)
        row["ok"] = True
    except (ValueError, OSError, http.client.HTTPException, threading.BrokenBarrierError) as exc:
        now = CLOCK()
        if "start_ns" in row and now >= deadline and "done_ns" not in row:
            exc = TimeoutError("total stream deadline exceeded")
        row.update(error_type=type(exc).__name__, error=str(exc)[:350])
    finally:
        row["observed_end_ns"] = CLOCK()
        if timer:
            timer.cancel()
        if conn:
            conn.close()
    return row


def run_group(args, round_no, width):
    group = {"kind": "group", "round": round_no, "concurrency": width}
    ready = threading.Barrier(width, action=lambda: group.update(release_ns=CLOCK()))
    with ThreadPoolExecutor(max_workers=width) as pool:
        jobs = [pool.submit(stream, args, ready, group, round_no, width, slot) for slot in range(width)]
        rows = [job.result() for job in jobs]
    starts = [r["start_ns"] for r in rows if "start_ns" in r]
    good = [r for r in rows if r["ok"]]
    group.update(valid_streams=len(good), ok=len(good) == width,
                 launch_skew_s=seconds_between(min(starts), max(starts)) if starts else None,
                 completion_tokens=None, cached_tokens=None, makespan_s=None,
                 group_tokens_per_s=None, group_decode_tokens_per_s_proxy=None)
    if group["ok"]:
        total = sum(r["usage"]["completion_tokens"] for r in rows)
        cached = sum(r["usage"]["prompt_tokens_details"]["cached_tokens"] for r in rows)
        done = max(r["done_ns"] for r in rows)
        makespan = seconds_between(group["release_ns"], done)
        first, last = min(r["first_text_ns"] for r in rows), max(r["finish_ns"] for r in rows)
        group.update(completion_tokens=total, cached_tokens=cached, last_done_ns=done,
                     makespan_s=makespan, group_tokens_per_s=rate(total, makespan),
                     group_decode_start_ns=first, group_decode_end_ns=last,
                     group_decode_tokens_per_s_proxy=rate(total, seconds_between(first, last)))
    return rows, group


def positive_float(value):
    number = float(value)
    if not 0 < number <= threading.TIMEOUT_MAX:
        raise argparse.ArgumentTypeError("expected finite positive seconds within platform limits")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", type=endpoint, default="http://127.0.0.1:8080", help="HTTP loopback origin")
    parser.add_argument("--model", default="basalt")
    parser.add_argument("--concurrency", type=int, nargs="+", choices=WIDTHS, default=WIDTHS)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--max-tokens", type=int, default=64)
    parser.add_argument("--allow-short", action="store_true", help="accept early stop; use actual usage for rates")
    parser.add_argument("--max-cached-tokens", type=int, default=0, help="per-stream cache allowance; 0 is strict cold")
    parser.add_argument("--timeout", type=positive_float, default=120, help="total per-stream deadline in seconds")
    parser.add_argument("--idle-timeout", type=positive_float, default=30, help="socket operation timeout in seconds")
    parser.add_argument("--seed", type=int, default=0, help="deterministic prompt task selection")
    parser.add_argument("--run-id", help="run namespace; random by default, use a fresh ID per measured run")
    parser.add_argument("--output", required=True, help="new JSONL path or '-' for stdout")
    args = parser.parse_args(argv)
    if min(args.rounds, args.max_tokens) < 1 or args.max_cached_tokens < 0:
        parser.error("rounds and max-tokens must be positive; max-cached-tokens must be nonnegative")
    if len(set(args.concurrency)) != len(args.concurrency):
        parser.error("concurrency values must be unique")
    if args.run_id is None:
        args.run_id = uuid.uuid4().hex
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", args.run_id) or not args.model.strip():
        parser.error("invalid run-id or empty model")
    args.api_key = os.getenv("BASALT_API_KEY")
    if args.api_key and not re.fullmatch(r"[\x21-\x7e]+", args.api_key):
        parser.error("invalid BASALT_API_KEY")
    try:
        fp = sys.stdout if args.output == "-" else open(args.output, "x", encoding="utf-8")
        try:
            def emit(row):
                print(json.dumps({"run_id": args.run_id, **row}, allow_nan=False), file=fp, flush=True)

            config = {k: v for k, v in vars(args).items() if k not in ("api_key", "output")}
            emit({"kind": "run", "schema_version": 1, "prompt_version": PROMPT_VERSION,
                  "clock": "perf_counter_ns", "path": PATH, "config": config})
            by_width = {width: [] for width in args.concurrency}
            for round_no in range(1, args.rounds + 1):
                for width in args.concurrency:
                    rows, group = run_group(args, round_no, width)
                    for row in rows:
                        emit(row)
                    emit(group)
                    by_width[width].append(group)
            ok = True
            for width, groups in by_width.items():
                valid = sum(g["ok"] for g in groups)
                complete = valid == len(groups)
                ok &= complete
                pooled = (rate(sum(g["completion_tokens"] for g in groups), sum(g["makespan_s"] for g in groups))
                          if complete else None)
                emit({"kind": "summary", "concurrency": width, "valid_rounds": valid, "rounds": len(groups),
                      "ok": complete, "pooled_group_tokens_per_s": pooled})
            if not ok:
                print("One or more groups failed validation; see stream errors in JSONL.", file=sys.stderr)
            return 0 if ok else 1
        finally:
            if fp is not sys.stdout:
                fp.close()
    except OSError as exc:
        print(f"Cannot write evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
