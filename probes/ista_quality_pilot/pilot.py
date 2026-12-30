"""T191: offline verifier for a one-prompt stock CLI process, not a launcher.

Trust boundary: pins, argv, process lifetime and both byte streams must come
from a reviewed parent. No stock CLI marker authenticates these on its own.
"""
from dataclasses import dataclass
import re

CAP = 16
MAX_PROMPT = 128
DEADLINE_MS = 300_000
# Independent public plumbing prompts only. No T124 inputs or scorer imports.
TASKS = (('Reply with digits only: what is 38 plus 47?', '85'),
         ('Reply with one uppercase word only: which is a fruit, PEAR or DESK?', 'PEAR'))
ORDER = ((0, 'A'), (0, 'B'), (1, 'B'), (1, 'A'))
T041 = '303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422'
ISTA = '8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae'


class Invalid(ValueError):
    pass


def require(ok, why):
    if not ok:
        raise Invalid(why)


def chat(question):
    # Single plain user turn; no system, tools, date, or thinking prefix.
    return '<｜begin▁of▁sentence｜><｜User｜>' + question + '<｜Assistant｜></think>'


@dataclass(frozen=True)
class Pins:
    executable: str
    pack: str
    image_sha: str
    pack_sha: str
    runtime_id: str   # separately frozen libraries, profiles, cwd, sanitized env
    codec_id: str     # binds encoder, tokenizer, vocabulary, strict byte decoder
    eos: int
    vocab: int
    prompts: tuple    # independently reviewed ordered token tuples


@dataclass(frozen=True)
class Observation:
    nonce: str
    instance: str     # stable process birth identity, NOT just pid
    argv: tuple
    image_sha: str
    pack_sha: str
    runtime_id: str
    start_ms: int
    reaped_ms: int
    exit_code: int
    timed_out: bool
    cancelled: bool
    stdout: bytes     # through EOF on both private pipes
    stderr: bytes


def arguments(pins, index):
    return (pins.executable, '--model', pins.pack, '--gpu', '0',
            '--max-context', '8192', '--kv', 'fp8', '--ple-io', 'direct',
            '--ram-reserve-mib', '12288', '--vram-reserve-mib', '4096',
            '--spec', '0', '--suffix-draft', '0', '--seed', '12417',
            '--temperature', '0', '--top-p', '1', '--greedy',
            '--max-new', str(CAP), '--eos-ids', str(pins.eos),
            '--tokens', ','.join(map(str, pins.prompts[index])))


def parse(pins, index, stdout, stderr):
    require(type(stdout) is bytes and 0 < len(stdout) <= 1024 and stdout.endswith(b'\n'), 'stdout')
    banner, *tokens = stdout[:-1].split(b'\n')
    require(re.fullmatch(rb'auto flags: resident [0-9]+\.[0-9] GB, pool-workers [1-9][0-9]*', banner), 'single-card tier')
    ids = []
    for line in tokens:
        require(re.fullmatch(rb'T (0|[1-9][0-9]{0,9})', line), 'token line')
        token = int(line[2:])
        require(token < pins.vocab, 'vocabulary')
        ids.append(token)
    # Strictly below the limit: no cap/EOS tie accepted in this pilot.
    require(2 <= len(ids) < CAP and ids[-1] == pins.eos and pins.eos not in ids[:-1], 'termination')
    require(type(stderr) is bytes and 0 < len(stderr) <= 2**20 and stderr.endswith(b'\n')
            and b'\0' not in stderr, 'stderr')
    require(not re.search(rb'(?i)\b(?:warning|error):', stderr), 'diagnostic')
    # Permit unrelated stock load/progress logs, not extra generation messages.
    logs = [s for s in stderr.splitlines() if b'basalt generate:' in s]
    require(len(logs) == 4 and re.fullmatch(rb'basalt generate: RAM floor [0-9]+\.[0-9] GiB of [0-9]+\.[0-9] GiB free', logs[0]), 'RAM or extra generation marker')
    logs = logs[1:]
    require(logs[0] == b'basalt generate: sampling greedy', 'sampler or drafts')
    prefix = re.fullmatch(rb'basalt generate: batched prefill ([1-9][0-9]{0,2}) tokens in [0-9]+ ms', logs[1])
    require(prefix and int(prefix[1]) == len(pins.prompts[index])-1, 'prefix')
    final = re.fullmatch(rb'basalt generate: prompt [0-9]+ ms, ([1-9][0-9]?) tokens in [0-9]+ ms', logs[2])
    require(final and int(final[1]) == len(ids), 'emitted count')
    return tuple(ids)


def evaluate(pins, codec, nonces, observations):
    """Return aggregates only after two complete pairs. No live codec supplied."""
    expected = ('fixture-only', 'fixture-only') if codec.identity == 'toy-v1' else (T041, ISTA)
    require(type(pins) is Pins and (pins.image_sha, pins.pack_sha) == expected and
            pins.runtime_id and pins.executable and pins.pack and pins.codec_id == codec.identity and
            type(pins.vocab) is int and type(pins.eos) is int and 0 <= pins.eos < pins.vocab <= 2**31 and
            codec.eos == pins.eos and codec.vocab == pins.vocab, 'pins')
    require(type(pins.prompts) is tuple and len(pins.prompts) == len(TASKS), 'prompt plan')
    for ids, (question, _) in zip(pins.prompts, TASKS):
        require(type(ids) is tuple and 2 <= len(ids) <= MAX_PROMPT and
                all(type(i) is int and 0 <= i < pins.vocab and i != pins.eos for i in ids) and
                ids == codec.encode(chat(question)), 'rendering')
    require(pins.prompts[0] != pins.prompts[1], 'prompt collision')
    require(type(nonces) is tuple and len(nonces) == len(ORDER) and
            all(type(n) is str and n for n in nonces) and len(set(nonces)) == len(nonces) and
            type(observations) is tuple and len(observations) == len(ORDER), 'schedule')
    seen, pairs, last = set(), [{}, {}], -1
    for (index, arm), nonce, obs in zip(ORDER, nonces, observations):
        require(type(obs) is Observation and obs.nonce == nonce and type(obs.instance) is str and
                obs.instance and obs.instance not in seen and obs.argv == arguments(pins, index) and
                (obs.image_sha, obs.pack_sha, obs.runtime_id) == (pins.image_sha, pins.pack_sha, pins.runtime_id),
                'launch')
        seen.add(obs.instance)
        require(type(obs.start_ms) is int and type(obs.reaped_ms) is int and
                obs.start_ms >= 0 and obs.start_ms >= last and 0 < obs.reaped_ms-obs.start_ms <= DEADLINE_MS and
                type(obs.exit_code) is int and obs.exit_code == 0 and obs.timed_out is False and
                obs.cancelled is False, 'lifetime')
        last = obs.reaped_ms
        ids = parse(pins, index, obs.stdout, obs.stderr)
        # The reviewed decoder must reject special/control IDs, not silently drop them.
        text = codec.decode_visible(ids[:-1])
        require(type(text) is str and text.strip() and '\ufffd' not in text and
                not re.search(r'(?i)<\s*/?\s*think\b|｜|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', text), 'visibility')
        pairs[index][arm] = (ids, text, text.strip(' \t\r\n') == TASKS[index][1])
    return dict(fixture=codec.identity == 'toy-v1', pairs=len(pairs),
                token_changes=sum(p['A'][0] != p['B'][0] for p in pairs),
                text_changes=sum(p['A'][1] != p['B'][1] for p in pairs),
                flips=sum(p['A'][2] != p['B'][2] for p in pairs),
                passes=sum(value[2] for p in pairs for value in p.values()),
                completion_tokens=sum(len(value[0]) for p in pairs for value in p.values()))
