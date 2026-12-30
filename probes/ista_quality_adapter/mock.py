"""In-memory T003-shaped fixture. No input files, network or Basalt imports."""
import json
from adapter import Observation, evaluate, q


def frames(plan):
    row = q.mock(plan)
    usage = row['usage']
    p, c = usage['prompt_tokens'], usage['completion_tokens']
    base = dict(id='chatcmpl-' + q.digest(['response', plan['client_request_id']])[:24],
                object='chat.completion.chunk', model=q.MODEL, created=1700000000)

    def chunk(delta, reason=None):
        return dict(base, choices=[dict(index=0, delta=delta, finish_reason=reason)])

    timing = dict(cache_n=0, prompt_n=p, prompt_ms=float(p), prompt_per_token_ms=1.0,
                  prompt_per_second=1000.0, predicted_n=c, predicted_ms=10.0*c,
                  predicted_per_token_ms=10.0, predicted_per_second=100.0, draft_n=0, draft_n_accepted=0)
    return [chunk(dict(role='assistant', content='')), chunk({}),
            *(chunk(dict(content=s)) for s in row['content']),
            dict(chunk({}, 'stop'), usage=None, timings=timing), dict(base, choices=[], usage=usage)]


def wire(objects):
    return b': keep-alive\n\n' + b''.join(b'data: ' + json.dumps(obj, ensure_ascii=False).encode('utf8') +
                                         b'\n\n' for obj in objects) + b'data: [DONE]\n\n'


def fixture(plan, objects=None):
    objects = frames(plan) if objects is None else objects
    data = wire(objects)
    rid = 'chatcmpl-' + q.digest(['response', plan['client_request_id']])[:24]
    evidence = dict(source='synthetic-v1', response_id=rid, client_request_id=plan['client_request_id'],
                    engine=plan['engine'].copy(), thinking=False, max_new=64, finish='stop', ignored=[],
                    gen_sampling=f" top_p=1.0 seed={plan['request']['seed']}")
    return Observation(plan, plan['client_request_id'], q.encode(plan['request']).encode(), 200,
                       'text/event-stream', evidence, (data[i:i+17] for i in range(0, len(data), 17)))


if __name__ == '__main__':
    print(q.encode(evaluate(fixture(plan) for plan in q.schedule())))
