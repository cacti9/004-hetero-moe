"""T061: reviewed history only. Preserve T060's pre- and post-flight classifiers."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_m8_launch as gate

ROOT = Path(__file__).resolve().parents[1]
PREFIX = '7721c99a182fdc197cd36a2a9dadd82535f36f9d651511a275ba4697d2e9a97d'
COUNT = 8424
PHONE = (7330255, 7330274, 7330574, 7330656, 7330848, 7331464, 7332750)
INVENTORY = 7333658
REASON = 'new fault, topology, or power event after shared-path recovery'


def install(h):
    original = h.classify
    def reviewed(kernel, target, end):
        h.need(len(kernel) >= COUNT and h.evidence.digest(kernel[:COUNT], True) == PREFIX,
               'T060 reviewed kernel prefix missing or changed')
        history, blockers = original(kernel, target, end)
        remaining, moved = [], []
        for reason, r in blockers:
            if reason == REASON and r.seq in PHONE + (INVENTORY,):
                moved.append(r.seq)
                label = 'NVIDIA DRM trace module inventory' if r.seq == INVENTORY else 'separate USB9 Samsung phone disconnect'
                history.append(('T061 reviewed: ' + label, r))
            else:
                remaining.append((reason, r))
        h.need(tuple(moved) == PHONE + (INVENTORY,), 'unexpected T060 blocker set')
        for r in kernel[COUNT:]:
            if 'WARNING:' in r.message or 'NVRM:' in r.message or '[nvidia-drm]' in r.message:
                remaining.append(('subsequent kernel warning or NVIDIA diagnostic', r))
        return history, remaining
    h.classify = reviewed


for module in {gate.post.health, gate.rev2.health}:
    install(module)


def replay():
    from dataclasses import replace
    path = ROOT / '.scratch/T060/mount-approved-probe/health-preflight'
    for h in (gate.rev2.health, gate.post.health):
        case = h.read_json(ROOT / '.scratch/T028/recovery.json')
        load = h.evidence.load
        kernel = load(path/'kernel.jsonl', case['boot_id'], True)
        index = load(path/'journal-index.jsonl', case['boot_id'], False)
        gate.rev2.bracket(load(path/'kernel-before.jsonl', case['boot_id'], True), index, kernel)
        t,e = h.recovery(case, kernel, index)
        classify = h.sample.__globals__['classify']
        hist, bad = classify(kernel,t,e)
        assert not bad and len([r for why,r in hist if why.startswith('T061 reviewed:')]) == 8
        for altered in [kernel[1:], kernel[:-1], kernel[::-1],
                        [replace(r,message='altered') if r.seq==INVENTORY else r for r in kernel]]:
            try: classify(altered,t,e)
            except ValueError: pass
            else: raise AssertionError('changed history accepted')
        def append(msg):
            row = replace(kernel[-1],seq=kernel[-1].seq+1, message=msg)
            return classify(kernel+[row],t,e)[1]
        assert not append('unrelated informational message')
        for msg in ['WARNING: nvidia-drm', 'NVRM: Xid (PCI:0000:01:00): 79', 'usb 9-1: USB disconnect, device number 10',
                    'pcieport 0000:18:00.0: AER: PCIe Bus Error', 'PM: suspend entry (deep)',
                    *[r.message for r in kernel if r.seq in PHONE+(INVENTORY,)]]:
            assert append(msg), msg
        print('PASS: reviewed 8, 4 altered prefixes refused, 13 new events refused')


if __name__ == '__main__':
    args = sys.argv[1:]
    if args == ['replay']:
        if not __debug__: raise RuntimeError('assertions required')
        replay()
    elif args and args[0] in ('sample','identity','clock'):
        gate.rev2.health.main(args)
    else:
        gate.main(args)
