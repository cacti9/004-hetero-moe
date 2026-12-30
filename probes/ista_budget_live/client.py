"""T186: two fixed, disjoint, greedy coding prompts. Never execute completions."""
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'basalt_client'))
import long_code as client

SUBJECTS = {
    'first': 'LRU cache project: implement a thread-safe weighted TTL cache with single-flight loading, eviction callbacks and persistence.',
    'second': 'Queue project: implement a thread-safe persistent priority task queue with retries, leases, delayed scheduling and dead letters.',
}
TASK = (' Write the complete Python 3 module with extensive documentation, type annotations, validation, debug statistics and an example CLI.'
        ' Include at least 45 complete runnable unittest cases, with concurrency tests, property checks and detailed docstrings.'
        ' Use only the standard library. Return one full Python source file starting with imports; no markdown and no prose outside code.'
        ' Include all tests in full, not abridged or templated.')


def main(phase):
    n = {'first': 512, 'second': 2048}[phase]
    def payload(*args):
        nonce, body = client.original_payload(*args)
        body['messages'][0]['content'] = SUBJECTS[phase] + TASK
        body.update(temperature=0, top_p=1., chat_template_kwargs={'enable_thinking': False})
        return nonce, body
    client.bench.payload = payload
    client.bench.sse = client.sse
    result = client.bench.main(['--endpoint', 'http://127.0.0.1:18942', '--concurrency', '1',
                                '--rounds', '1', '--max-tokens', str(n), '--timeout', '400',
                                '--idle-timeout', '90', '--run-id', 'stock-budget-' + phase,
                                '--output', phase + '.jsonl'])
    if result:
        return result
    data = ''.join(client.chunks).encode()
    if not data.strip():
        raise ValueError('no visible output')
    with Path(phase + '.sha256').open('x') as f:
        print(hashlib.sha256(data).hexdigest(), len(data), file=f)
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1]))
