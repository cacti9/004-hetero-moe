"""Synthetic transcript codec. Not a trusted transport or a live observation API."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'probes/ista_receipts'))
import receipts as r


def launch(p, fault='ok'):
    try:
        return subprocess.run([ROOT / '.scratch/T172/mock', p.nonce, p.pair, p.arm, fault],
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
                              check=False, env={'LC_ALL': 'C'})
    except subprocess.TimeoutExpired as exc:
        raise r.Invalid('timeout') from exc


def records(data):
    r.require(0 < len(data) <= 512000 and data.endswith(b'\n'), 'framing')
    for line in data[:-1].decode('ascii').split('\n'):
        r.require(re.fullmatch(r'[!-~]+(?: [!-~]+)*', line), 'malformed record')
        yield line.split(' ')


def num(value):
    r.require(re.fullmatch(r'0|[1-9][0-9]{0,14}', value), 'integer')
    return int(value)


def flag(value):
    r.require(value in ('0', '1'), 'flag')
    return value == '1'


def layer(nonce, fields):
    tag, seq, il, matched, computed, applied, joined, launched, *slots = fields
    r.require(tag == 'L' and 6 <= len(slots) <= 48, 'layer framing')
    ids, owners, pointers = [], [], []
    for slot in slots:
        eid, owner, ptr = slot.split('/')
        ids.append(num(eid))
        owners.append(owner)
        pointers.append(ptr)
    return r.Layer(nonce, num(seq), num(il), tuple(ids), tuple(owners), num(matched),
                   num(computed), num(applied), tuple(pointers), flag(joined), flag(launched))


def unpack(proc):
    """No expected plan or expected counts here. Seal only the observed mock frames."""
    r.require(proc.returncode == 0, 'child failed')
    try:
        frames = records(proc.stderr)
        tag, nonce, pair, arm = next(frames)
        r.require(tag == 'B', 'begin')
        # T167 fixture names stand for a mock binding, never measured provenance.
        binding = r.pin(nonce, pair, arm)
        steps = []
        while True:
            fields = next(frames)
            if fields[0] == 'E':
                break
            tag, seq, phase, pos, pick, sync, *tokens = fields
            r.require(tag == 'S' and len(steps) < 68 and 1 <= len(tokens) <= 8, 'step framing')
            layers = [layer(nonce, next(frames)) for _ in range(40)]
            steps.append(r.Step(nonce, num(seq), phase, num(pos), tuple(map(num, tokens)),
                                None if pick == '-1' else num(pick), tuple(layers), flag(sync)))
        _, reason, drained, n_prompt, n_output, *terminal = fields
        r.require(next(frames, None) is None, 'trailing frame')
        ids = []
        for tag, token in records(proc.stdout):
            r.require(tag == 'T', 'stdout framing')
            ids.append(num(token))
        # The sole invented visible answer uses the toy vocabulary 321/322.
        visible = bool(ids[:-1]) and all(i in (321, 322) for i in ids[:-1])
        final = r.Completion(nonce, reason, reason == 'cancel', flag(drained), visible,
                             num(n_prompt), num(n_output), r.digest(tuple(map(num, terminal))),
                             r.ledger(binding, steps))
        return r.Child(binding, tuple(steps), final, tuple(ids), proc.returncode, False)
    except r.Invalid:
        raise
    except (StopIteration, ValueError) as exc:
        raise r.Invalid('malformed transcript') from exc


def batch(plan):
    return r.paired(plan, tuple(unpack(launch(p)) for p in plan))
