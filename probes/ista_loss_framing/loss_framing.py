"""T209: strict post-reap framing only. No process, file or scoring API."""
import math
import re
import struct
import sys

from probes.ista_pilot_framing.framing import normalize

VOCAB = 129_280
STRIDE = 4 * VOCAB
MAX_PROMPT = 768
EOS = 1


def _check(ok, why):
    if not ok:
        raise ValueError(why)


def validate(prompt_ids, stdout, stderr, logits, *, eos_indices=(), l0_mx=False):
    """Return N read-only float32 rows after checking the entire observation.

    The trusted parent must bind the frozen tuple to the actual argv and verify
    launch identity, fresh output, status, resource guards and teardown first.
    Row i predicts the ID after input i; the last row has no in-prompt label.
    """
    _check(type(prompt_ids) is tuple and 2 <= len(prompt_ids) <= MAX_PROMPT and
           all(type(x) is int and 0 <= x < VOCAB for x in prompt_ids), 'prompt')
    # T211: T208 includes 18 teacher-forced EOS delimiters. Stop applies only to emit(),
    # not adapter_prompt(). Original callers continue to reject all EOS inputs.
    _check(type(eos_indices) is tuple and all(type(i) is int for i in eos_indices) and
           tuple(i for i,t in enumerate(prompt_ids) if t==EOS)==eos_indices,'prompt EOS positions')
    n = len(prompt_ids)
    _check(type(stdout) is bytes and 0 < len(stdout) <= 128 + 13*n and stdout.endswith(b'\n'), 'stdout')
    _check(type(logits) is bytes and len(logits) == STRIDE*n, 'logits length')
    _check(sys.byteorder == 'little' and struct.calcsize('f') == 4, 'unsupported float layout')

    # T204's 1024-byte cap concerns short T191 output. Use its placement
    # check on just the complete banner; validate every remaining line here.
    banner, *records = stdout[:-1].split(b'\n')
    _check(len(records) == n, 'prediction count')
    _, canonical = normalize(banner+b'\n', stderr, l0_mx=l0_mx)
    generation = [line for line in canonical.splitlines() if b'basalt generate:' in line]
    _check(len(generation) == 3 and re.fullmatch(
        rb'basalt generate: RAM floor \d+\.\d GiB of \d+\.\d GiB free', generation[0]) and
        generation[1] == b'basalt generate: sampling greedy' and re.fullmatch(
        rb'basalt generate: prompt \d+ ms, 1 tokens in \d+ ms', generation[2]), 'generation')

    matrix = memoryview(logits).cast('f')
    rows = []
    for i,line in enumerate(records):
        prefix = f'R {i} '.encode('ascii') if i < n-1 else b'T '
        token = line[len(prefix):]
        _check(line.startswith(prefix) and re.fullmatch(rb'0|[1-9]\d{0,5}',token)
               and int(token) < VOCAB, 'prediction record')
        row = matrix[i*VOCAB:(i+1)*VOCAB]
        _check(all(map(math.isfinite,row)), 'nonfinite logit')
        # ops.cu:better chooses the lowest index among equal maxima.
        best = max(row)
        pick = int(token)
        _check(row[pick] == best and best not in row[:pick], 'prediction mismatch')
        rows.append(row)
    return tuple(rows)
