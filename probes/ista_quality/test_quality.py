import io
import unittest
from collections import Counter

import quality as q


def wire(rows):
    return ("".join(q.encode(row) + "\n" for row in rows)).encode()


def score(data):
    return q.score(io.BytesIO(data))


class QualityTest(unittest.TestCase):
    def setUp(self):
        self.plan = list(q.schedule())
        self.rows = list(map(q.mock, self.plan))

    def test_keys(self):
        # Independent reductions of the fixed exercises, not eval/exec of any text.
        code = [5+4, 0+2+2, (3*(4)+4) % 11, "oat" + "lbc", "735", "-3 -2",
                -4*10+1, "Z"+"bba", 4+9+16+25, "1 1 2 2 0", "x"+"va"+"qn", 31 & 15]
        logic = ["ONZEBR"[::-1], "OCAT", "4M2I7N9T", 19*3, "DHR"+"OEA"+"GNT", "KPNB",
                 format(0b1101010 ^ 0b0101010, "07b"), "CADB", 8+5+3,
                 "XYZZYX".translate(str.maketrans("XYZ", "ZXY")), "K3P2K1T2", "NESW"[(1-2+3) % 4]]
        self.assertEqual([k for _, k in q.TASKS.values()], list(map(str, code+logic)))
        self.assertEqual(len(set(p for p, _ in q.TASKS.values())), 24)

    def test_design(self):
        self.assertEqual(len({p['client_request_id'] for p in self.plan}), 192)
        self.assertEqual(self.plan, list(q.schedule()))
        first, blocks, requests = Counter(), Counter(), {}
        for x, y in zip(self.plan[::2], self.plan[1::2]):
            self.assertEqual({x['arm'], y['arm']}, {'A', 'B'})
            for k in ('task', 'round', 'request', 'engine'):
                self.assertEqual(x[k], y[k])
            task = x['task']
            self.assertEqual(requests.setdefault(task, x['request']), x['request'])
            first[task, x['arm']] += 1
            blocks[x['round'], task.split('-')[0], x['arm']] += 1
        self.assertEqual((len(first), set(first.values())), (48, {2}))
        self.assertEqual((len(blocks), set(blocks.values())), (16, {6}))

    def test_known_pairs(self):
        result = score(wire(self.rows))
        self.assertEqual(result['counts'], dict(a_only=14, b_only=12, both_fail=10, both_pass=60,
                                                 exact_text_equal=40))
        self.assertAlmostEqual(result['pass_delta_B_minus_A']['mean'], -2/96)
        self.assertAlmostEqual(result['completion_delta_B_minus_A']['mean'], 20/96)
        self.assertAlmostEqual(result['outcome_flips']['mean'], 26/96)
        self.assertAlmostEqual(result['text_drift']['mean'], 56/96)

    def test_opaque_content_and_no_false_certainty(self):
        for row in self.rows:
            key = q.TASKS[row['plan']['task']][1]
            row['content'] = key if row['plan']['arm'] == 'A' else key + '\nraise Exception()'
        result = score(wire(self.rows))
        self.assertEqual(result['counts']['a_only'], 96)
        self.assertAlmostEqual(result['outcome_flips']['hoeffding95'][0], 0.72277869, places=5)

    def test_coverage(self):
        data = wire(self.rows)
        for broken in [b'', data[:-1], data + b'{}\n', data.replace(b'{', b'{"ok":true,', 1),
                       wire(self.rows[:-1]), wire(self.rows[:1] + self.rows[:-1]),
                       wire(self.rows[1::-1] + self.rows[2:]), b' ' * 65536 + data]:
            with self.assertRaises(q.Invalid):
                score(broken)

    def test_reject_mutations(self):
        for path, value in [('ok', False), ('done', 1), ('finish_reason', 'length'), ('content', '\t'),
                            ('response_model', 'candidate'), ('reasoning_content', 'hidden'), ('error', 'x'),
                            ('server_timings.cache_n', 1), ('usage.prompt_tokens_details.cached_tokens', False),
                            ('usage.completion_tokens_details.reasoning_tokens', 1), ('usage.total_tokens', 99),
                            ('usage.completion_tokens', True), ('plan.request.temperature', False),
                            ('plan.request.messages', []), ('plan.request.seed', 0), ('plan.request.max_tokens', 65),
                            ('plan.request.chat_template_kwargs.enable_thinking', True), ('plan.engine.suffix', True),
                            ('plan.arm', 'C'), ('plan.suite', 'other'), ('plan.client_request_id', 'duplicate')]:
            with self.subTest(path=path):
                row = q.mock(self.plan[0])
                # Detach nested plan from the expected fixture.
                row['plan'] = next(q.schedule())
                obj = row
                *parts, field = path.split('.')
                for part in parts:
                    obj = obj[part]
                obj[field] = value
                with self.assertRaises(q.Invalid):
                    q.validate(row, self.plan[0])

    def test_consistent_totals_still_fail(self):
        usage = self.rows[1]['usage']
        usage['prompt_tokens'] += 1
        usage['total_tokens'] += 1
        with self.assertRaisesRegex(q.Invalid, 'prompt token mismatch'):
            score(wire(self.rows))
        usage['completion_tokens'] = q.CAP + 1
        usage['total_tokens'] = usage['prompt_tokens'] + q.CAP + 1
        with self.assertRaisesRegex(q.Invalid, 'invalid token count'):
            score(wire(self.rows))


if __name__ == '__main__':
    unittest.main()
