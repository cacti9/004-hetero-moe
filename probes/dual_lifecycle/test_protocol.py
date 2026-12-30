"""Synthetic trace reducer only. No clock, IPC, subprocess, TT, or filesystem APIs."""
import unittest


# Fictional approved snapshot, NOT an inference about present node numbers.
A = '19'
B = '49'
IDENTITY = {A: ('0000:19:00.0', '8FB73AF33254E512', 1),
            B: ('0000:49:00.0', '616688798A8467F5', 0)}


def ready(card):
    return (card, 'ready', *IDENTITY[card], 0, 'sole-local-no-remote')


def sequence():
    yield ('pair', 'reserved-preflight')
    for card in (A, B):
        yield (card, 'spawn')
        yield ready(card)
        if card == A:
            yield ('pair', 'only-A-held-B-idle')
    for card in (A, B):
        yield (card, 'submit-once')
        yield (card, 'exact-' + card)
    for card in (A, B):
        yield (card, 'drained')
        yield (card, 'resources-released')
    for card in (B, A):
        yield (card, 'closing')
        yield (card, 'close-true')
        yield (card, 'wrapper-dropped')
        yield (card, 'reaped', 0)
        yield (card, 'immediate-clean')
    yield ('pair', 'postflight-clean')


TRACE = tuple(sequence())


class MockPair:
    """Ordered mock facts/permissions. A failure permanently revokes forward progress."""
    def __init__(self):
        self.index = 0
        self.active = set()
        self.failure = None
        self.cleanup = []
        self.exits = {}

    def observe(self, event):
        # Reap facts come from the mock supervisor, not worker stdout. Even a
        # premature/signal exit removes the worker from the containment set.
        if (len(event) == 3 and event[1] == 'reaped' and event[0] in self.active
                and type(event[2]) is int):
            self.active.remove(event[0])
            self.exits[event[0]] = event[2]
        if self.failure is not None:
            return
        if (self.index == len(TRACE) or event != TRACE[self.index] or
                tuple(map(type, event)) != tuple(map(type, TRACE[self.index]))):
            self.failure = (self.index, event)
            self.cleanup.append(('cancel-only', frozenset(self.active)))
            return
        if event[1] == 'spawn':
            self.active.add(event[0])
        self.index += 1

    def expire_grace(self):
        # Virtual deadlines. A kill request is not an observed exit.
        if self.failure is not None and self.active and len(self.cleanup) <= 2:
            action = 'term' if len(self.cleanup) == 1 else 'kill'
            self.cleanup.append((action, frozenset(self.active)))

    def finish(self):
        if self.index != len(TRACE):
            self.observe(('pair', 'end-of-input'))
        return self.failure is None and not self.active and self.exits == {A: 0, B: 0}


def replay(events):
    pair = MockPair()
    for event in events:
        pair.observe(event)
    return pair


class TestPair(unittest.TestCase):
    def test_serial_work_overlapping_lifetimes(self):
        self.assertTrue(replay(TRACE).finish())
        for card in (A, B):
            at_submit = replay(TRACE[:TRACE.index((card, 'submit-once'))])
            self.assertEqual(at_submit.active, {A, B})

    def test_every_missing_duplicate_or_truncated_milestone(self):
        for i, event in enumerate(TRACE):
            with self.subTest(event=event):
                self.assertFalse(replay(TRACE[:i]).finish())
                self.assertFalse(replay(TRACE[:i] + TRACE[i+1:]).finish())
                self.assertFalse(replay(TRACE[:i] + (event,) + TRACE[i:]).finish())

    def test_error_timeout_or_coordinator_shutdown_at_every_boundary(self):
        for i in range(len(TRACE)):
            for reason in ('timeout', 'shutdown', 'holder-change', 'journal-gap'):
                pair = replay(TRACE[:i])
                active = pair.active.copy()
                pair.observe(('pair', reason))
                self.assertEqual(pair.cleanup, [('cancel-only', active)])
                for event in TRACE[i:]:
                    pair.observe(event)
                self.assertEqual(pair.index, i)
                self.assertFalse(pair.finish())
                self.assertEqual(pair.failure, (i, ('pair', reason)))

    def test_wrong_endpoint_or_logical_id(self):
        for card, other in ((A, B), (B, A)):
            i = TRACE.index(ready(card))
            for field in range(2, 7):
                wrong = list(ready(card))
                wrong[field] = ready(other)[field] if field < 5 else (1 if field == 5 else 'extra')
                self.assertFalse(replay(TRACE[:i] + (tuple(wrong),) + TRACE[i+1:]).finish())

    def test_failure_cancels_without_starting_second(self):
        pair = replay(TRACE[:TRACE.index(ready(A))])
        pair.observe((A, 'open-failed'))
        pair.observe((B, 'spawn'))
        self.assertEqual(pair.active, {A})
        pair.observe((A, 'reaped', 1))
        pair.expire_grace()
        self.assertEqual(pair.cleanup, [('cancel-only', {A})])
        self.assertFalse(pair.finish())

    def test_shutdown_faults(self):
        for card in (A, B):
            for expected, bad in [('exact-' + card, 'mismatch'), ('drained', 'drain-error'),
                                  ('close-true', 'close-false'), ('wrapper-dropped', 'hang'),
                                  ('immediate-clean', 'holder-leak')]:
                i = TRACE.index((card, expected))
                pair = replay(TRACE[:i] + ((card, bad),) + TRACE[i+1:])
                self.assertEqual(pair.index, i)
                self.assertFalse(pair.finish())
            i = TRACE.index((card, 'reaped', 0))
            for rc in (-11, 1, 124, False):
                self.assertFalse(replay(TRACE[:i] + ((card, 'reaped', rc),) + TRACE[i+1:]).finish())

    def test_crash_during_close_and_stuck_peer(self):
        pair = replay(TRACE[:TRACE.index((B, 'close-true'))])
        pair.observe((B, 'reaped', -11))
        pair.expire_grace()
        pair.expire_grace()
        self.assertEqual(pair.cleanup, [('cancel-only', {A}), ('term', {A}), ('kill', {A})])
        self.assertEqual(pair.active, {A})
        self.assertFalse(pair.finish())
        pair.observe((A, 'reaped', -9))
        self.assertEqual(pair.exits, {A: -9, B: -11})
        self.assertFalse(pair.finish())

    def test_early_zero_not_success_and_graceful_peer_never_resumes(self):
        pair = replay(TRACE[:TRACE.index((B, 'submit-once'))])
        pair.observe((A, 'reaped', 0))
        self.assertEqual(pair.cleanup, [('cancel-only', {B})])
        pair.observe((B, 'reaped', 0))
        pair.expire_grace()
        self.assertFalse(pair.active)
        self.assertEqual(len(pair.cleanup), 1)
        self.assertFalse(pair.finish())


if __name__ == '__main__':
    unittest.main(verbosity=2)
