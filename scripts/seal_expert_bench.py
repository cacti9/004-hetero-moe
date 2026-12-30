"""Extend the unmodified T038 seal to T037 and test its new log contract offline."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import expert_bench_launch as log
import generate_expert_smoke_seal as base

lab = base.LAB
out = lab / '.scratch/expert-bench-launch'
rows = (1, 2, 4, 8, 32)

def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def test_log():
    # Reuse the real single-row runtime diagnostics, but synthesize the benchmark events.
    src = base.OUT / 'authorized-smoke/r1'
    text = (src / 'device.log').read_text()
    head = text[:text.index('expert: all five workloads enqueued')]
    teardown = text[text.index(log.DRAIN):text.index('gate packed rows=')]
    metrics = text[text.index('gate packed rows='):text.index('expert: packed comparisons passed')]
    tail = text.split('expert: packed comparisons passed rows=1\n')[1]
    timing = 'rows=1 first_ns=5000 warmups=10 samples=200 p50_ns=100 p95_ns=200 p99_ns=300 (host wall time, nearest rank)\n'
    for r in rows:
        run = out / 'mock' / f'r{r}'
        case = (head + metrics * 2 + timing + teardown + tail).replace(str(src), str(run)).replace('rows=1 ', f'rows={r} ')
        result = log.check_log(case, run)
        require(result['p50_ns'] == 100 and result['rows'] == r, 'incorrect parser result')
        for old, new in [('p99_ns=300', 'p99_ns=50'), ('samples=200', 'samples=20'), ('nonzero_padding=0', 'nonzero_padding=1'),
                         ('mesh close returned 1', 'mesh close returned 0'), ('gate packed', 'up packed'), ('max_abs=0.015625', 'max_abs=3'),
                         (f'rows={r} ', 'rows=3 '), ('physical=1', 'physical=0'), ('warmups=10', 'warmups=1')]:
            try:
                log.check_log(case.replace(old, new, 1), run)
            except (ValueError, RuntimeError):
                continue
            raise ValueError('missed malformed log: ' + old)
    print('5 synthetic benchmark logs and 45 negative tests passed')


def seal():
    prior = base.OUT / 'launch.sha256'
    require(base.digest(prior) == '4536569cd6c11db2c072b573731dbf21fca323a623d82eda3ab1fff0df9bb51b', 'smoke seal changed')
    paths = {prior, Path(__file__).resolve()}
    for line in prior.read_text().splitlines():
        sha, name = line.split('  ', 1)
        p = Path(name)
        require(base.digest(p) == sha, f'changed dependency: {name}')
        paths.add(p)
    binary = lab / '.scratch/expert-bench/expert_bench_physical'
    require(base.digest(binary) == 'f4e7fd3686d07b8ae0c3bb459586dbd19e5ffb03a2de2811d47080ec88af653b', 'benchmark changed')
    pins = binary.with_name('pins.inc')
    require(base.digest(pins) == base.digest(lab / '.scratch/expert-host/pins.inc'), 'fixture pins differ')
    paths.update([binary, pins, *base.dynamic_closure({binary})])
    paths.update(base.tree(lab / 'probes/expert_bench', {'__pycache__'}))
    paths.update(lab / 'scripts' / s for s in ('expert_bench_launch.py', 'check_expert_bench_mount.sh', 'run_expert_bench.sh'))
    files = json.loads((base.FIXTURE / 'manifest.json').read_text())['files']
    for r in rows:
        for key in ('input', *(s + '-packed' for s in log.STAGES)):
            f = base.FIXTURE / f'{key}-r{r}.bf16'
            require(base.digest(f) == files[f.name]['sha256'], f'fixture drift: {f}')
            paths.add(f)
    dest = out / 'launch.sha256'
    with dest.open('x') as stream:
        for p in sorted(paths):
            stream.write(f'{base.digest(p)}  {p}\n')
    print(len(paths), base.digest(dest))


if __name__ == '__main__':
    test_log()
    seal()
