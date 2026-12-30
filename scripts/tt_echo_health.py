"""Bracket T028 index capture with two kernel reads; accept only verified growth."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_health_t028 as health

original = health.capture_journal


def bracket(first, index, last):
    indexed = [r.meta for r in index if r.transport == 'kernel']
    health.need([r.meta for r in first] == indexed[:len(first)], 'initial kernel/index mismatch')
    health.need(first == last[:len(first)], 'kernel was not append-only')
    health.evidence.crosscheck(last, index)


def capture(path, kernel):
    if kernel:
        original(path.with_name('kernel-before.jsonl'), True)
        return
    original(path, False)
    last = path.with_name('kernel.jsonl')
    original(last, True)
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-', '')
    load = health.evidence.load
    bracket(load(path.with_name('kernel-before.jsonl'),boot,True), load(path,boot,False), load(last,boot,True))
    # The original policy now classifies the complete second kernel snapshot.


health.capture_journal = capture
if __name__ == '__main__':
    health.main(sys.argv[1:])
