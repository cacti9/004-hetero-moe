import unittest
from adapter import evaluate, normalize, q
from mock import frames, fixture, wire


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.plan = next(q.schedule())

    def reject(self, obs):
        with self.assertRaises(q.Invalid):
            normalize(obs, self.plan)

    def test_round_trip(self):
        for plan in q.schedule():
            self.assertEqual(normalize(fixture(plan), plan), q.mock(plan))
        self.assertEqual(evaluate(map(fixture, q.schedule()))['pairs'], 96)

    def test_split_utf8_and_crlf(self):
        chunks = frames(self.plan)
        chunks[2]['choices'][0]['delta']['content'] = ' λ😺\n'
        obs = fixture(self.plan)
        raw = wire(chunks).replace(b'\n', b'\r\n')
        obs.fragments = (bytes([b]) for b in raw)
        self.assertTrue(normalize(obs, self.plan)['content'].startswith(' λ😺\n'))

    def test_missing_or_corrupt_end(self):
        raw = wire(frames(self.plan))
        for data in (raw[:-1], raw[:-14], raw+raw, raw+b'\n', b'data: [DONE]\n\n',
                     raw.replace(b'{', b'{"created":1,', 1), raw.replace(b'0.0', b'NaN', 1),
                     raw.replace(b'chatcmpl', b'\xff'), b'X'*262145, b'data: {bad}\n\n'):
            obs = fixture(self.plan)
            obs.fragments = [data]
            self.reject(obs)

    def test_refusal_or_unsupported_delta(self):
        for delta in ({'refusal': 'declined'}, {'reasoning_content': 'x'}, {'tool_calls': []},
                      {'content': None}, {'role': 'assistant'}, {'content': 'ok', 'refusal': 'no'}):
            chunks = frames(self.plan)
            chunks[2]['choices'][0]['delta'] = delta
            self.reject(fixture(self.plan, chunks))
        for field, value in [('status', 403), ('media_type', 'application/json'), ('client_request_id', 'bad'),
                             ('plan', list(q.schedule())[1]), ('request_body', b'{}')]:
            obs = fixture(self.plan)
            setattr(obs, field, value)
            self.reject(obs)

    def test_missing_or_ignored_settings(self):
        for field, value in [('gen_sampling', ''), ('gen_sampling', ' top_p=1.0'), ('max_new', 32),
                             ('ignored', ['seed']), ('thinking', True), ('finish', 'cancel'), ('finish', 'error'),
                             ('engine', dict(self.plan['engine'], suffix=True)), ('client_request_id', 'bad'),
                             ('response_id', 'chatcmpl-'+'0'*24)]:
            obs = fixture(self.plan)
            obs.evidence[field] = value
            self.reject(obs)
        obs = fixture(self.plan)
        del obs.evidence['finish']
        self.reject(obs)
        for extra in ({'seed': False}, {'rep_pen_slope': 2}, {'mirostat': 1}, {'temperature': 0.5},
                      {'chat_template_kwargs': {'enable_thinking': True}}):
            obs = fixture(self.plan)
            obs.request_body = q.encode({**self.plan['request'], **extra}).encode()
            self.reject(obs)

    def test_chunk_order_and_fields(self):
        c = frames(self.plan)
        for malformed in (c[1:], c[:-1], c[:-2], c+ [c[-1]], c[:-2]+c[-2:][::-1],
                          c[:-1]+[c[2], c[-1]], [dict(error='refusal')]+c):
            self.reject(fixture(self.plan, malformed))
        for idx, path, value in [(1, ['id'], 'wrong'), (2, ['model'], 'other'), (-1, ['created'], 2),
                                 (2, ['choices', 0, 'index'], False), (2, ['error'], 'x'),
                                 (-2, ['choices', 0, 'finish_reason'], 'length'), (-2, ['timings'], {}),
                                 (-2, ['timings', 'cache_n'], 1), (-2, ['timings', 'predicted_n'], 999),
                                 (-2, ['timings', 'draft_n'], 4), (-1, ['usage', 'total_tokens'], 42),
                                 (-1, ['usage', 'completion_tokens_details', 'reasoning_tokens'], 1)]:
            chunks = frames(self.plan)
            obj = chunks[idx]
            for field in path[:-1]:
                obj = obj[field]
            obj[path[-1]] = value
            self.reject(fixture(self.plan, chunks))

    def test_batch_binding(self):
        a, b, *_ = q.schedule()
        with self.assertRaisesRegex(q.Invalid, 'missing observation'):
            evaluate([fixture(a)])
        with self.assertRaisesRegex(q.Invalid, 'plan binding'):
            evaluate([fixture(b), fixture(a)])
        obs = fixture(a)
        chunks = frames(b)
        for chunk in chunks:
            chunk['id'] = obs.evidence['response_id']
        replay = fixture(b, chunks)
        replay.evidence['response_id'] = obs.evidence['response_id']
        with self.assertRaisesRegex(q.Invalid, 'replayed'):
            evaluate([obs, replay])


if __name__ == '__main__':
    unittest.main()
