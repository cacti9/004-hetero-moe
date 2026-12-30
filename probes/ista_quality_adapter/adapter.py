"""Offline only. Validate synthetic Basalt envelopes, then feed unchanged T124."""
import io
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ista_quality'))
import quality as q


@dataclass
class Observation:
    plan: dict
    client_request_id: str  # recorded X-Client-Request-Id (not the chatcmpl id)
    request_body: bytes
    status: int
    media_type: str
    evidence: dict  # independent side record; these facts are NOT in SSE
    fragments: Iterable[bytes]


def parse(data):
    obj = json.loads(data.decode('utf-8'), object_pairs_hook=q.unique)
    q.encode(obj)  # reject NaN, infinities and exponent overflow
    return obj


def events(fragments):
    """T003's one data line + blank line, not a general EventSource reader."""
    body = bytearray()
    for i, block in enumerate(fragments):
        q.require(i < 65536 and type(block) is bytes and len(body)+len(block) <= 262144, 'stream bound')
        body.extend(block)
    lines = io.BytesIO(body)
    while line := lines.readline():
        q.require(len(line) <= 65536 and line.endswith(b'\n') and lines.readline() in (b'\n', b'\r\n'),
                  'invalid SSE framing')
        line = line[:-1].removesuffix(b'\r')
        q.require(b'\r' not in line, 'invalid carriage return')
        if line == b': keep-alive':
            continue
        q.require(line.startswith(b'data: '), 'unexpected SSE field')
        if line == b'data: [DONE]':
            q.require(not lines.read(1), 'trailing SSE data')
            return
        yield parse(line[6:])
    raise q.Invalid('missing DONE')


def timing_counts(timing, usage):
    required = {'cache_n', 'prompt_n', 'predicted_n', 'prompt_ms', 'prompt_per_token_ms',
                'prompt_per_second', 'predicted_ms', 'predicted_per_token_ms', 'predicted_per_second'}
    optional = {'read_ms', 'read_per_second', 'decode_windows', 'decode_window_tokens', 'draft_n', 'draft_n_accepted'}
    q.require(required <= timing.keys() <= required | optional, 'timing schema')
    for key, val in timing.items():
        if key in ('draft_n', 'draft_n_accepted', 'cache_n'):
            q.require(type(val) is int and val == 0, 'cache or draft')
        elif key in ('prompt_n', 'predicted_n', 'decode_windows', 'decode_window_tokens'):
            q.require(type(val) is int and val >= 0, 'timing count')
        else:
            q.require(val is None or (type(val) in (float, int) and val >= 0), 'invalid timing')
    q.require(timing['prompt_n'] == usage['prompt_tokens'] and timing['predicted_n'] == usage['completion_tokens'],
              'timing/usage mismatch')
    return {'cache_n': timing['cache_n']}


def _normalize(obs, expected):
    q.require(q.encode(obs.plan) == q.encode(expected) and obs.client_request_id == expected['client_request_id'],
              'plan binding')
    req = expected['request']
    q.require(type(obs.request_body) is bytes and len(obs.request_body) <= 65536 and
              q.encode(parse(obs.request_body)) == q.encode(req), 'wire request')
    q.require(type(obs.status) is int and obs.status == 200 and obs.media_type == 'text/event-stream', 'HTTP refusal')
    rid = obs.evidence['response_id']
    q.require(re.fullmatch(r'chatcmpl-[a-f0-9]{24}', rid), 'response id')
    required = dict(source='synthetic-v1', response_id=rid, client_request_id=obs.client_request_id,
                    engine=expected['engine'], max_new=req['max_tokens'], thinking=False,
                    gen_sampling=f" top_p=1.0 seed={req['seed']}", finish='stop', ignored=[])
    q.require(q.encode(obs.evidence) == q.encode(required), 'unverified or changed settings/finish')

    state = 'role'
    created = None
    parts = []
    for obj in events(obs.fragments):
        if created is None:
            created = obj['created']
            q.require(type(created) is int and created > 0, 'timestamp')
        base = dict(id=rid, created=created, model=q.MODEL, object='chat.completion.chunk')
        if state == 'usage':
            usage = obj['usage']
            base.update(choices=[], usage=usage)
            state = 'end'
        else:
            q.require(state != 'end', 'extra chunk')
            choice = obj['choices'][0]
            delta = choice['delta']
            finish = choice['finish_reason']
            if state == 'role':
                q.require(delta == {'role': 'assistant', 'content': ''} and finish is None, 'missing role')
                state = 'answer'
            elif finish is not None:
                q.require(finish == 'stop' and delta == {} and parts, 'truncation/refusal/no content')
                timing = obj['timings']
                base.update(usage=None, timings=timing)
                state = 'usage'
            elif delta != {}:  # empty heartbeat
                q.require(type(delta) is dict and set(delta) == {'content'} and
                          type(delta['content']) is str and delta['content'], 'non-content delta')
                parts.append(delta['content'])
            base['choices'] = [dict(index=0, delta=delta, finish_reason=finish)]
        q.require(q.encode(obj) == q.encode(base), 'chunk shape or identity')
    q.require(state == 'end', 'missing terminal usage')
    row = dict(plan=obs.plan, ok=True, done=True, response_model=q.MODEL, finish_reason='stop',
               content=''.join(parts), reasoning_content='', usage=usage, server_timings=timing_counts(timing, usage))
    q.validate(row, expected)
    return row


def normalize(obs, expected):
    try:
        return _normalize(obs, expected)
    except q.Invalid:
        raise
    except (AttributeError, KeyError, IndexError, TypeError, ValueError, RecursionError, OverflowError):
        raise q.Invalid('malformed observation') from None


def evaluate(observations):
    """All-or-nothing: preserve T124 order, unique response ids and scoring gates."""
    rows = io.BytesIO()
    seen = set()
    it = iter(observations)
    for plan in q.schedule():
        obs = next(it, None)
        q.require(obs is not None, 'missing observation')
        row = normalize(obs, plan)
        rid = obs.evidence['response_id']
        q.require(rid not in seen, 'replayed response')
        seen.add(rid)
        rows.write(q.encode(row).encode() + b'\n')
    sentinel = object()
    q.require(next(it, sentinel) is sentinel, 'extra observation')
    rows.seek(0)
    return q.score(rows)
