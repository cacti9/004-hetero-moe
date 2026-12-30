"""Offline normalized stock/stock protocol. No client, generated-code execution or model access."""
import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from statistics import fmean

from tasks import suite

TASKS = suite()
CAP = 64
ROUNDS = 4
SCHEDULE_SEED = 12417
MODEL = "stock-fixture-v1"


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


SUITE_ID = digest(TASKS)


def schedule():
    """Hash-shuffle blocks; balance first position by family/round and within task."""
    for r in range(ROUNDS):
        first_a = set()
        for family in ("logic", "code"):
            group = sorted((t for t in TASKS if t.startswith(family)),
                           key=lambda t: digest([SCHEDULE_SEED, "arm", r // 2, t]))
            first_a.update(group[:len(group) // 2])
        blocks = sorted(TASKS, key=lambda t: digest([SCHEDULE_SEED, "block", r, t]))
        for task in blocks:
            arms = "AB" if (task in first_a) != bool(r % 2) else "BA"
            for arm in arms:
                request = dict(model=MODEL, n=1, stream=True, stream_options={"include_usage": True},
                               temperature=0, top_p=1, max_tokens=CAP,
                               seed=int(digest(["seed", task])[:7], 16),
                               chat_template_kwargs={"enable_thinking": False},
                               messages=[{"role": "user", "content": TASKS[task][0]}])
                yield dict(protocol="offline-stock-repeat-v1", suite=SUITE_ID, schedule_seed=SCHEDULE_SEED,
                           task=task, round=r, arm=arm, client_request_id=digest([SUITE_ID, r, task, arm])[:24],
                           engine=dict(build=MODEL, slots=1, speculation=False, suffix=False, capture=False,
                                       cache=False, thinking=False), request=request)


def mock(plan):
    """Deliberately inject benign whitespace drift, task errors and token changes."""
    task, r, arm = plan["task"], plan["round"], plan["arm"]
    i = int(task.split("-")[1])
    variant = (i + r) % 8
    wrong = variant == 0 or (arm == "A" and variant == 1) or (arm == "B" and variant == 2)
    answer = "?" if wrong else TASKS[task][1]
    content = answer + ("\n" if arm == "B" and variant in (3, 4) else "")
    p, c = 80 + i, 1 + len(content)
    return dict(plan=plan, ok=True, done=True, response_model=MODEL, finish_reason="stop",
                content=content, reasoning_content="", server_timings={"cache_n": 0},
                usage=dict(prompt_tokens=p, completion_tokens=c, total_tokens=p+c,
                           prompt_tokens_details={"cached_tokens": 0},
                           completion_tokens_details={"reasoning_tokens": 0}))


class Invalid(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Invalid(reason)


def unique(items):
    obj = dict(items)
    require(len(items) == len(obj), "duplicate JSON key")
    return obj


def validate(row, expected):
    # Require the exact normalized schema, not Python's bool/int or int/float equality.
    require(type(row) is dict and encode(row.get("plan")) == encode(expected), "plan/order mismatch")
    require(row.get("ok") is True and row.get("done") is True, "error/incomplete")
    require(row.get("finish_reason") == "stop", "truncated/non-stop")
    text = row.get("content")
    require(type(text) is str and text.strip() and len(text.encode()) <= 4096, "empty/invalid content")
    usage = row["usage"]
    p, c = usage["prompt_tokens"], usage["completion_tokens"]
    require(type(p) is int and 0 < p <= 8192 and type(c) is int and 0 < c <= CAP, "invalid token count")
    canonical = dict(plan=expected, ok=True, done=True, response_model=MODEL, finish_reason="stop",
                     content=text, reasoning_content="", server_timings={"cache_n": 0},
                     usage=dict(prompt_tokens=p, completion_tokens=c, total_tokens=p+c,
                                prompt_tokens_details={"cached_tokens": 0},
                                completion_tokens_details={"reasoning_tokens": 0}))
    require(encode(row) == encode(canonical), "response/usage mismatch")
    return text, c, p


def interval(values, low, high):
    # Hoeffding for independent task clusters, not independent completions.
    mean = fmean(values)
    radius = (high-low) * math.sqrt(math.log(40)/(2*len(values)))
    return dict(mean=mean, hoeffding95=[max(low, mean-radius), min(high, mean+radius)])


def summarize(pairs):
    counts = Counter(both_pass=0, both_fail=0, a_only=0, b_only=0, exact_text_equal=0)
    tokens = Counter(A=0, B=0)
    clusters = defaultdict(list)
    for (task, _), pair in pairs.items():
        (a, ca, _), (b, cb, _) = pair["A"], pair["B"]
        key = TASKS[task][1]
        pa, pb = a.strip(" \t\r\n") == key, b.strip(" \t\r\n") == key
        counts[("both_fail", "a_only", "b_only", "both_pass")[pa + 2*pb]] += 1
        counts["exact_text_equal"] += a == b
        tokens.update(A=ca, B=cb)
        clusters[task].append((a != b, pa != pb, pb-pa, cb-ca))
    task_means = [tuple(map(fmean, zip(*rows))) for rows in clusters.values()]
    drift, flips, delta, cost = zip(*task_means)
    return dict(protocol_valid=True, source="offline-fixture-only", suite=SUITE_ID,
                tasks=len(clusters), rounds=ROUNDS, pairs=len(pairs), streams=2*len(pairs),
                counts=counts, completion_tokens=tokens, text_drift=interval(drift, 0, 1),
                outcome_flips=interval(flips, 0, 1), pass_delta_B_minus_A=interval(delta, -1, 1),
                completion_delta_B_minus_A=interval(cost, 1-CAP, CAP-1))


def score(stream):
    pairs, prompts = defaultdict(dict), {}
    for index, plan in enumerate(schedule(), 1):
        line = stream.readline(65537)
        require(line and len(line) <= 65536 and line.endswith(b"\n"), f"missing/invalid line {index}")
        row = json.loads(line.decode("utf-8"), object_pairs_hook=unique)
        result = validate(row, plan)
        task = plan["task"]
        require(prompts.setdefault(task, result[2]) == result[2], "prompt token mismatch")
        pairs[task, plan["round"]][plan["arm"]] = result
    require(not stream.read(1), "extra data")
    return summarize(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "mock", "score"))
    mode = parser.parse_args().mode
    if mode != "score":
        for plan in schedule():
            print(encode(mock(plan) if mode == "mock" else plan))
        return 0
    try:
        result = score(sys.stdin.buffer)
    except (ValueError, TypeError, KeyError, RecursionError, OSError) as e:
        print(encode(dict(protocol_valid=False, reason=str(e) if isinstance(e, Invalid) else "invalid input")))
        return 1
    print(encode(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
