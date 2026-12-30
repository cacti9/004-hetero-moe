"""CPU tests with fixed T191 public questions; no process launch or model calls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from codec import Codec, FROZEN, OUT, pinned


class PilotCodec(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.codec = Codec()
        cls.p = cls.codec.pilot

    def test_pins(self):
        c = self.codec
        self.assertEqual(c.identity, FROZEN)
        self.assertEqual(pinned(OUT/'freeze.json', FROZEN), c.payload)
        self.assertEqual(sum(v[1] for v in c.freeze['sections'].values()), 4641224)
        self.assertEqual(tuple(map(len,c.prompts)), (17,22))
        self.assertEqual(c.eos, 1)
        self.assertEqual(c.vocab, 129280)
        with self.assertRaises(ValueError):
            pinned(OUT/'freeze.json', '0'*64)

    def test_chat(self):
        c = self.codec
        for (question, _), ids in zip(self.p.TASKS,c.prompts):
            text = self.p.chat(question)
            self.assertEqual(c.encode(text), ids)
            self.assertNotEqual(tuple(c._tok.encode(text, parse_special=False)), ids)
            self.assertEqual(ids.count(0), 1)
            self.assertNotIn(c.eos, ids)
            for altered in (text+' ', text.replace('</think>','<think>'), question):
                with self.assertRaises(ValueError):
                    c.encode(altered)

    def test_cli_shape_and_count(self):
        # Exercise the T191 argument formatter and byte parser, not any launch attestation.
        p, c = self.p, self.codec
        pins = p.Pins('fixture', 'fixture', 'fixture', 'fixture', 'fixture', c.identity, c.eos, c.vocab, c.prompts)
        for j, (_,answer) in enumerate(p.TASKS):
            args = p.arguments(pins, j)
            for flag, expected in (('--eos-ids','1'), ('--spec','0'), ('--suffix-draft','0'),
                                   ('--max-new','16'), ('--seed','12417'), ('--top-p','1'), ('--temperature','0')):
                self.assertEqual(args[args.index(flag)+1], expected)
            self.assertLess(args.index('--seed'), args.index('--greedy'))
            self.assertEqual(tuple(map(int,args[args.index('--tokens')+1].split(','))), c.prompts[j])
            ids = tuple(c._tok.encode(answer))+(c.eos,)
            out = b'auto flags: resident 10.0 GB, pool-workers 1\n'+b''.join(b'T %d\n'%i for i in ids)
            logs = (b'basalt generate: RAM floor 12.0 GiB of 42.0 GiB free\n'
                    b'basalt generate: sampling greedy\n'
                    b'basalt generate: batched prefill %d tokens in 0 ms\n'
                    b'basalt generate: prompt 1 ms, %d tokens in 0 ms\n')%(len(c.prompts[j])-1,len(ids))
            observed = p.parse(pins, j, out, logs)
            self.assertEqual(c.decode_visible(observed[:-1]), answer)
            with self.assertRaises(p.Invalid):
                p.parse(pins, j, out + b'T 1\n', logs)

    def test_reject_invisible(self):
        c = self.codec
        raw = c._tok._encode_plain
        for ids in [[], [True], [-1], [c.vocab], [c.eos], *[[i] for i in c.freeze['controls']],
                    raw(' '), raw('<think>'), raw('</think>'), raw('\x00'), raw('\u200b'), raw('�')]:
            with self.assertRaises(ValueError):
                c.decode_visible(ids)
        bad = next(i for i,t in enumerate(c._tok.token_types) if t==1 and c._tok.token_bytes(i)==b'\xff')
        with self.assertRaises(UnicodeDecodeError):
            c.decode_visible([bad])
        self.assertEqual(c.decode_visible(raw(' 85\n')), ' 85\n')


if __name__ == '__main__':
    unittest.main()
