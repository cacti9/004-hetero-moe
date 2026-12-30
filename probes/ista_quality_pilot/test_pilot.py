"""Invented CLI bytes; no process launcher, engine, model tokenizer or holdout."""
import unittest
from dataclasses import replace
from pilot import CAP, DEADLINE_MS, ORDER, TASKS, Invalid, Observation, Pins, arguments, chat, evaluate


class Toy:
    identity, eos, vocab = 'toy-v1', 2, 512

    def encode(self, text):
        return tuple(ord(c) + 10 if c.isascii() else 400 + ord(c) % 100 for c in text)

    def decode_visible(self, ids):
        if not all(10 <= i <= 137 for i in ids):
            raise Invalid('special token')
        return ''.join(chr(i-10) for i in ids)


codec = Toy()
PINS = Pins('mock-bin', 'mock-pack', 'fixture-only', 'fixture-only', 'mock-runtime', codec.identity,
            codec.eos, codec.vocab, tuple(codec.encode(chat(q)) for q, _ in TASKS))
NONCES = ('zero', 'one', 'two', 'three')


def fixture(i, answer, tokens=None):
    task, _ = ORDER[i]
    ids = codec.encode(answer)+(codec.eos,) if tokens is None else tokens
    out = b'auto flags: resident 50.0 GB, pool-workers 1\n'
    out += ''.join(f'T {token}\n' for token in ids).encode('ascii')
    log = ('basalt load: mock only\nbasalt generate: RAM floor 13.0 GiB of 77.0 GiB free\n'
           'basalt generate: sampling greedy\n'
           f'basalt generate: batched prefill {len(PINS.prompts[task])-1} tokens in 13 ms\n'
           f'basalt generate: prompt 27 ms, {len(ids)} tokens in 82 ms\n').encode('ascii')
    return Observation(NONCES[i], f'fake-birth-{i}', arguments(PINS, task), PINS.image_sha,
                       PINS.pack_sha, PINS.runtime_id, i*1000, i*1000+890, 0, False, False, out, log)


ROWS = tuple(fixture(i, answer) for i, answer in enumerate(('85', '85\n', 'DESK', 'PEAR')))


class Pilot(unittest.TestCase):
    def reject(self, row):
        with self.assertRaises(Invalid):
            evaluate(PINS, codec, NONCES, (row,)+ROWS[1:])

    def test_two_pairs(self):
        self.assertEqual(evaluate(PINS, codec, NONCES, ROWS),
                         dict(fixture=True, pairs=2, token_changes=2, text_changes=2,
                              flips=1, passes=3, completion_tokens=17))
        repeats = tuple(fixture(i, TASKS[t][1]) for i, (t, _) in enumerate(ORDER))
        result = evaluate(PINS, codec, NONCES, repeats)
        self.assertEqual((result['passes'], result['flips'], result['text_changes']), (4, 0, 0))

    def test_launch(self):
        a = ROWS[0]
        for change in [dict(image_sha='other'), dict(pack_sha='other'), dict(runtime_id='other'),
                       dict(nonce='stale'), dict(instance=ROWS[1].instance), dict(start_ms=-1),
                       dict(reaped_ms=1001), dict(reaped_ms=0), dict(reaped_ms=DEADLINE_MS+1),
                       dict(exit_code=-9), dict(exit_code=False), dict(cancelled=True), dict(timed_out=True),
                       dict(argv=a.argv+('--serve',)), dict(argv=a.argv[:-1]+('1,2',))]:
            self.reject(replace(a, **change))
        for flag in ('--spec', '--suffix-draft', '--seed', '--temperature', '--top-p', '--eos-ids', '--max-new'):
            args = list(a.argv)
            args[args.index(flag)+1] = '999'
            self.reject(replace(a, argv=tuple(args)))

    def test_no_rescue(self):
        for obs in (ROWS[:-1], ROWS+ROWS[:1], ROWS[::-1], ROWS[:-1]+(replace(ROWS[-1], exit_code=1),)):
            with self.assertRaises(Invalid):
                evaluate(PINS, codec, NONCES, obs)
        with self.assertRaises(Invalid):
            evaluate(PINS, codec, NONCES, ROWS[:2]+ROWS[:2])
        with self.assertRaises(Invalid):
            evaluate(replace(PINS, prompts=PINS.prompts[::-1]), codec, NONCES, ROWS)

    def test_applied_markers(self):
        a = ROWS[0]
        for old, new in [(b'sampling greedy', b'sampling temperature=1'), (b'batched prefill ', b'batched prefill 1'),
                         (b'3 tokens in 82', b'4 tokens in 82'), (b'prompt 27', b'prompt interrupted')]:
            self.reject(replace(a, stderr=a.stderr.replace(old, new)))
        for extra in (b'basalt generate: sampling greedy\n', b'basalt generate: windows 1\n',
                      b'basalt tier: warning: fallback\n', b'basalt tier: error: sync\n'):
            self.reject(replace(a, stderr=a.stderr+extra))
        self.reject(replace(a, stderr=a.stderr[:-1]))
        self.reject(replace(a, stdout=a.stdout.split(b'\n', 1)[1]))
        self.reject(replace(a, stderr=a.stderr.replace(b'RAM floor', b'RAM')))
        self.reject(replace(a, stdout=a.stdout.replace(b'T 66', b'T 066')))

    def test_terminal(self):
        for ids in [(2,), (10, 2, 2), (30, 2, 30), (30, 30), (30,)*CAP,
                    (30,)*(CAP-1)+(2,), (30,)*CAP+(2,), (512, 2), (400, 2)]:
            self.reject(fixture(0, '', ids))
        a = ROWS[0]
        for raw in (b'', a.stdout[:-1], a.stdout+b'\n', a.stdout+b'T 1\n', b'T 01\nT 2\n',
                    b'T -1\nT 2\n', b'T 30\r\nT 2\n', b'R 1\n'+a.stdout, b'X'*1025):
            self.reject(replace(a, stdout=raw))

    def test_visibility(self):
        for text in ('\t  ', '<think>x', '</THINK>', '\0', '<think>'):
            self.reject(fixture(0, text))
        # Visible non-answers count as failures, not invalid records.
        self.assertEqual(evaluate(PINS, codec, NONCES, (fixture(0, 'No.'),)+ROWS[1:])['passes'], 2)


if __name__ == '__main__':
    unittest.main()
