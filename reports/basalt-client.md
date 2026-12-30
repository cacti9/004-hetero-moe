# T043 — offline Basalt streaming benchmark client

Implemented a Python 3.10+ stdlib client, a loopback SSE fixture, and tests in [`probes/basalt_client/`](../probes/basalt_client/). **Verified against the local mock only.** No Basalt process, model, GPU, or external network was used. Client concurrency is offered load, not an observation of scheduler occupancy, batch size, or grouped kernels.

## Run it

From the repository root (use a new output path; existing files are not overwritten):

```sh
mkdir -p .scratch/T043
# Terminal 1: synthetic HTTP fixture, no model
python3 -B probes/basalt_client/mock_server.py --port 18080
# Terminal 2: default sweep, explicitly configured here
python3 -B probes/basalt_client/bench.py --endpoint http://127.0.0.1:18080 \
  --model basalt --concurrency 1 2 4 8 --rounds 3 --max-tokens 64 \
  --output .scratch/T043/mock-replay.jsonl
```

For a future authorized stock Basalt run, change `--endpoint` and `--model` to match the already-running local server and use a new output path. `--endpoint` takes an origin, not `/v1`. The client accepts only direct HTTP loopback origins and does not follow redirects. Optional `BASALT_API_KEY` is read from the environment and omitted from evidence. `--timeout` (120 s default) is a total per-stream deadline; `--idle-timeout` (30 s) bounds socket operations. Neither retries nor warmups are hidden in the run. First-round results can include server initialization; use a separately documented warmup with a different run ID if needed.

## Pinned API findings

Stock `.scratch/T003/basalt` was clean at `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`.

- [`serve/handler_chat.py:32–76`](../.scratch/T003/basalt/serve/handler_chat.py#L32) validates single-choice chat, accepts `max_tokens` (`max_completion_tokens` takes precedence if both are present), and streams flushed SSE followed by `[DONE]`. [`serve/api/openai.py:99–131`](../.scratch/T003/basalt/serve/api/openai.py#L99) emits an initial empty role delta and potentially empty heartbeat/progress deltas before emitting text in `delta.reasoning_content` or `delta.content`. None of the control events mark TTFT.
- With `stream_options.include_usage: true`, [`serve/api/openai.py:151–167`](../.scratch/T003/basalt/serve/api/openai.py#L151) emits a finish choice with optional `timings`, followed by `choices: []` with `usage`. `usage.completion_tokens` counts the whole completion; `reasoning_tokens` is a breakdown, not additional tokens. Server `timings.predicted_ms` is engine-reported decode time rounded to 0.1 ms ([`serve/service_core.py:156–174`](../.scratch/T003/basalt/serve/service_core.py#L156)); Basalt's own `predicted_per_second` can use an engine count distinct from API usage. The client does not substitute that rate.
- [`serve/handler.py:170–207`](../.scratch/T003/basalt/serve/handler.py#L170) distinguishes session identity from `X-Client-Request-Id`. The client sends only the latter and uses a unique first-line case ID, not a shared system prompt or history. Neither uniqueness nor omitted session IDs is a cache bypass: stock matches prompt prefixes across slots, checkpoints and parked conversations ([`docs/running.md:51–86`](../.scratch/T003/basalt/docs/running.md#L51)). The client requires `usage.prompt_tokens_details.cached_tokens` to agree with finish `timings.cache_n` because the stock service defaults the former to zero when timings are unavailable ([`serve/service.py:692–694`](../.scratch/T003/basalt/serve/service.py#L692)). Strict default is **zero reported reused prompt tokens**. `--max-cached-tokens N` admits an explicitly bounded partial reuse (e.g., template tokens); those results are not strictly cold. This check is based on server telemetry, not independent proof of engine or weight cache state.
- Actual stock parallelism depends on model support, `--max-running`, and KV capacity ([`docs/running.md:22–49`](../.scratch/T003/basalt/docs/running.md#L22)). To establish co-decoding or a hardware batch shape, collect independent server/engine evidence in a future run; neither simultaneous release nor rising client throughput demonstrates either.

## Workload, boundaries, and validation

The prompt corpus is synthetic Python exercises. Task selection is fixed by `--seed` and round, so all widths in a round use the same task. Prompt text and case IDs are deterministic for the given seed, run ID, width, round and slot; by default a new random run ID prevents repeating whole prompts across invocations. Supply `--run-id` to reproduce fixture inputs, not to repeat a supposedly cold run against the same server state. Requests use `temperature: 0`; the client does not claim identical output across configurations. `--max-tokens` sets a cap, not an EOS override. The default requires the actual usage to equal that cap; `--allow-short` admits a positive shorter completion and all rates still use actual usage. No streaming chunk is counted as a token.

Each group prepares independent requests and waits on a common barrier; the barrier timestamps release on the monotonic `perf_counter_ns` clock. Each connection opens after release. Groups run sequentially, and the JSONL includes measured client start skew. All offsets/rates use client monotonic timestamps unless explicitly attributed to the server:

| Evidence | Definition |
|---|---|
| `ttft_s` | Request start (before TCP connect) to dispatch of first complete SSE event with nonempty reasoning or final-answer text, including whitespace. Includes connect, queue, prefill, buffering, and network/client observation; not engine first-token time. |
| `e2e_s` | Request start to complete `[DONE]` event. Records also carry header, first reasoning/content, last text, finish, and usage timestamps when observed. |
| `server_decode_tokens_per_s` | `usage.completion_tokens / (timings.predicted_ms / 1000)` if `predicted_n` agrees with usage and decode time is positive; otherwise null. Uses server time and usage counts. |
| `client_post_ttft_tokens_per_s_proxy` | `usage.completion_tokens / (finish - first text)`; a wall-clock proxy with the whole usage numerator, not an inter-token rate. SSE coalescing and hidden/delayed text can shift the boundary, and the first event has no known token count to subtract. |
| `group_tokens_per_s` | Sum of valid streams' completion usage divided by barrier release to the last `[DONE]`. Includes launch skew, connect, queuing, prefill, generation, and terminal SSE overhead. |
| `group_decode_tokens_per_s_proxy` | Same sum divided by earliest first text to latest finish; may overlap other streams' queue/prefill. This is not a server decode counter or kernel throughput. |
| `pooled_group_tokens_per_s` | For a width with all rounds valid, total usage divided by the sum of group makespans (excludes inter-round gaps). |

JSONL records include `run` config, per-`stream` request/response IDs, exact synthetic payload, actual usage, optional server timing, observed boundaries and errors, per-round `group` records, and per-width `summary` records. A stream is invalid on HTTP/SSE errors, timeout, truncation, missing terminal finish/usage/`[DONE]`, no text/reasoning, or invalid usage/budget/cache. A partially valid group keeps individual stream evidence but publishes no group rate; any invalid group makes the exit status 1. CLI/output failures return 2. A deadline watchdog interrupts even a stream still delivering heartbeats; the idle timeout catches inactive sockets.

## Offline verification

```sh
python3 -B -m unittest discover -s probes/basalt_client -v
```

- **6 tests passed**, with parameterized failure cases ([test log](../.scratch/T043/tests.log)). The fixture gate releases no replies until all expected requests have reached the server; a serialized client would time out. Tests cover split UTF-8 writes, CRLF/multiline events, keepalives, reasoning-first and reasoning-only replies, stream/HTTP errors, malformed or truncated events, usage/cache/token-budget validation, both timeout types, and partial-group suppression.
- [Positive JSONL](../.scratch/T043/mock.jsonl): three complete rounds at 1/2/4/8, 45 unique requests, 12 valid groups, 2,880 usage tokens. Per-group totals were 64/128/256/512 respectively and zero reported reused tokens. All streams identified reasoning first. The largest recorded client launch skew was under 0.5 ms in this fixture. Two text events per stream accounted for 64 reported tokens, showing that rates do not derive from SSE event counts. The fixture supplied 32 ms engine decode timing; the derived 2,000 tok/s is a test of the calculation, **not** a stock Basalt measurement.
- [Negative JSONL](../.scratch/T043/mock-invalid.jsonl): one of two replies reported 2 cached tokens; exit 1, one valid stream recorded, no group or pooled rate.
