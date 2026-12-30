"""Synthetic v1 in-memory evidence only. No process, transport or model access."""
from dataclasses import asdict, dataclass
import hashlib
import json

ARMS = ('step-stock', 'shadow-I', 'I', 'F', 'MSE')
KEYS = ((0, 100), (0, 101), (39, 102))  # invented, never a real mapping
PROMPT = tuple(range(1000, 1026))
EOS = 2
# Exact effective configuration, not defaults inferred from a command line.
POLICY = 'mock-v1/greedy/seed=12417/p=1/cap=64/eos=2/cold/solo/text/no-thinking/no-drafts/no-cache/step8'


class Invalid(ValueError):
    pass


def require(ok, why):
    if not ok:
        raise Invalid(why)


def digest(*items):
    raw = json.dumps(items, separators=(',', ':'), sort_keys=True, allow_nan=False)
    return hashlib.sha256(raw.encode('ascii')).hexdigest()


@dataclass(frozen=True)
class Binding:
    nonce: str
    pair: str
    arm: str
    build: str
    manifest: str
    pack: str
    tokenizer_template: str
    policy: str
    prompt: str


def pin(nonce, pair, arm):
    require(type(nonce) is str and nonce and type(pair) is str and pair, 'identity')
    require(type(arm) is str and arm in ARMS, 'mode')
    source = 'I' if arm == 'shadow-I' else arm
    return Binding(nonce, pair, arm, digest('mock-build', arm), digest('mock-bundle', source, KEYS),
                   'mock-pack', 'mock-tokenizer/template', POLICY, digest(PROMPT))


@dataclass(frozen=True)
class Layer:
    nonce: str
    seq: int
    layer: int
    ids: tuple[int, ...]           # router order, t*6+k
    owners: tuple[str, ...]        # native final classification
    matched: int                   # independent key mask
    computed: int                  # verified provider receipts
    applied: int                   # actual pointer identity, before enqueue
    pointers: tuple[str, ...]      # normalized bank:row, not addresses
    joined: bool                   # all native dependencies drained / released
    launched: bool                 # sum enqueue checked


@dataclass(frozen=True)
class Step:
    nonce: str
    seq: int
    phase: str
    pos: int
    inputs: tuple[int, ...]
    pick: int | None
    layers: tuple[Layer, ...]
    synced: bool                   # success after final dependent work


@dataclass(frozen=True)
class Completion:
    nonce: str
    reason: str
    cancelled: bool
    drained: bool
    visible: bool                 # checked nonempty, no hidden reasoning
    n_prompt: int
    n_output: int
    output_hash: str
    ledger_hash: str


@dataclass(frozen=True)
class Child:
    observed: Binding
    steps: tuple[Step, ...]
    final: Completion
    stdout_ids: tuple[int, ...]   # independent parent-side observation
    exit_code: int
    timed_out: bool


def ledger(binding, steps):
    return digest('mock-ledger-v1', asdict(binding), [asdict(s) for s in steps])


def counters():
    return dict(rows=0, opportunities=0, matched=0, computed=0, applied=0,
                completed_reference=0, groups=0, visits=0, touched_rows=0,
                per_key=[0]*3, owners={'main': 0, 'cpu': 0, 'reading': 0})


def account(layer, width, arm, stats, touched):
    n = 6 * width
    for field in (layer.ids, layer.owners, layer.pointers):
        require(type(field) is tuple and len(field) == n, 'slot count')
    require(all(type(i) is int and 0 <= i < 384 for i in layer.ids), 'router id')
    require(all(len(set(layer.ids[j:j+6])) == 6 for j in range(0, n, 6)), 'duplicate id')
    require(layer.joined is True and layer.launched is True, 'join or sum failure')
    selected = 0
    groups = set()
    ownership = {}
    for r, (eid, owner, ptr) in enumerate(zip(layer.ids, layer.owners, layer.pointers)):
        require(type(owner) is str and owner in stats['owners'], 'owner')
        require(ownership.setdefault(eid, owner) == owner, 'split group')
        key = (layer.layer, eid)
        hit = key in KEYS
        if hit:
            selected |= 1 << r
            groups.add(eid)
            touched.add(r // 6)
            stats['per_key'][KEYS.index(key)] += 1
            stats['owners'][owner] += 1
        bank = 'device' if owner == 'main' else 'host'
        if hit and arm in ('I', 'F', 'MSE'):
            bank = 'ref'
        require(type(ptr) is str and ptr == f'{bank}:{r}', 'pointer or destination')
    compute = selected if arm != 'step-stock' else 0
    apply = selected if arm in ('I', 'F', 'MSE') else 0
    for name, expected in [('matched', selected), ('computed', compute), ('applied', apply)]:
        value = getattr(layer, name)
        require(type(value) is int and value == expected, name + ' mask')
        stats[name] += value.bit_count()
    stats['groups'] += len(groups)
    stats['visits'] += bool(groups)
    stats['opportunities'] += n


def verify(expected, child):
    require(type(expected) is Binding and expected == pin(expected.nonce, expected.pair, expected.arm), 'plan')
    require(type(child) is Child and type(child.observed) is Binding and child.observed == expected, 'binding')
    require(type(child.exit_code) is int and child.exit_code == 0 and child.timed_out is False, 'process')
    f = child.final
    require(type(f) is Completion and f.nonce == expected.nonce and f.reason == 'eos' and
            f.cancelled is False and f.drained is True and f.visible is True, 'terminal')
    out = child.stdout_ids
    require(type(out) is tuple and 2 <= len(out) <= 64 and
            all(type(i) is int and 0 <= i < 4096 for i in out) and
            out[-1] == EOS and EOS not in out[:-1], 'first EOS')
    require(type(f.n_prompt) is int and f.n_prompt == len(PROMPT) and type(f.n_output) is int and
            f.n_output == len(out) and f.output_hash == digest(out), 'usage or output')
    schedule = [('prefix', PROMPT[i:min(i+8, 25)], None) for i in range(0, 25, 8)]
    schedule.append(('last_prompt', PROMPT[-1:], out[0]))
    schedule.extend(('generation', (a,), b) for a, b in zip(out, out[1:]))
    require(type(child.steps) is tuple and len(child.steps) == len(schedule), 'step count')
    result = {phase: counters() for phase in ('prefix', 'last_prompt', 'generation')}
    pos = 0
    for seq, (step, (phase, tokens, pick)) in enumerate(zip(child.steps, schedule), 1):
        require(type(step) is Step and step.nonce == expected.nonce and type(step.seq) is int and
                step.seq == seq and type(step.pos) is int and step.pos == pos and step.phase == phase,
                'step identity')
        require(type(step.inputs) is tuple and all(type(i) is int for i in step.inputs) and
                step.inputs == tokens and type(step.pick) is type(pick) and step.pick == pick, 'token chain')
        require(type(step.layers) is tuple and len(step.layers) == 40 and step.synced is True, 'step incomplete')
        stats = result[phase]
        touched = set()
        for il, layer in enumerate(step.layers):
            require(type(layer) is Layer and layer.nonce == expected.nonce and type(layer.seq) is int and
                    layer.seq == seq and type(layer.layer) is int and layer.layer == il, 'layer identity')
            account(layer, len(tokens), expected.arm, stats, touched)
        stats['touched_rows'] += len(touched)
        stats['rows'] += len(tokens)
        # Only a synced step can convert submitted pointers to completed work.
        stats['completed_reference'] += sum(l.applied.bit_count() for l in step.layers)
        pos += len(tokens)
    require(pos == len(PROMPT) + len(out) - 1 and f.ledger_hash == ledger(expected, child.steps), 'ledger')
    return result


def paired(plan, children):
    """One precommitted ordered batch. No partial results or global replay store."""
    require(type(plan) is tuple and len(plan) >= 2 and len(plan) % 2 == 0 and
            type(children) is tuple and len(plan) == len(children), 'batch size')
    seen, pairs, results = set(), set(), []
    for i, (p, c) in enumerate(zip(plan, children)):
        require(type(p) is Binding and type(p.nonce) is str and p.nonce not in seen, 'replay')
        seen.add(p.nonce)
        stats = verify(p, c)
        if i % 2 == 0:
            require(p.pair not in pairs, 'duplicate pair')
            pairs.add(p.pair)
        else:
            require(p.pair == plan[i-1].pair, 'pair mismatch')
        results.append(stats)
    return tuple(results)
