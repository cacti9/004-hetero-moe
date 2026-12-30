"""Deterministic, single-layer toy model; not a Basalt implementation."""
from dataclasses import dataclass


@dataclass
class Slot:
    expert: int | None = None
    state: str = 'vacant'  # vacant, ready, reading, reserved


class Cache:
    def __init__(self, ram, gpu=(), policy='stock'):
        self.slots = [Slot(x, 'ready' if x is not None else 'vacant') for x in ram]
        self.gpu = set(gpu)  # completed extension copies only
        self.busy = set()  # identities participating in unfinished transfers
        self.transfer = None
        self.policy = policy
        self.stamp = {x: 0 for x in ram if x is not None}
        self.tick = 0
        self.reads = {}  # identity -> slot index; None means failed on settlement
        self.count = dict(opportunities=0, eligible=0, changed=0, file=0,
                          shared=0, fallback=0, gpu_retired=0, created=0)
        self.check()

    def check(self):
        owners = [s.expert for s in self.slots if s.expert is not None]
        assert len(owners) == len(set(owners)), 'double RAM mapping'
        assert all((s.state == 'vacant') == (s.expert is None) for s in self.slots)
        assert all(self.slots[i].state == 'reading' and self.slots[i].expert == e
                   for e, i in self.reads.items())

    def settle_reads(self, failed=()):
        for e, i in self.reads.items():
            s = self.slots[i]
            if e in failed:
                s.expert, s.state = None, 'vacant'
            else:
                s.state = 'ready'
        self.reads.clear()
        self.check()

    def victim(self, protected):
        candidates = [(self.stamp.get(s.expert, 0), s.expert, i)
                      for i, s in enumerate(self.slots)
                      if s.state == 'ready' and s.expert not in protected
                      and s.expert not in self.busy]
        if not candidates:
            return None
        stock = min(candidates)
        dup = [c for c in candidates if c[1] in self.gpu]
        self.count['opportunities'] += 1
        self.count['eligible'] += len(dup)
        preferred = min(dup) if dup else stock
        self.count['changed'] += preferred != stock
        return (preferred if self.policy == 'duplicate' else stock)[2]

    def lookup(self, ids):
        # Serialized boundary: previous batch settled; whole group protected before selection.
        self.settle_reads()
        protected = {e for e in ids if e is not None and e >= 0}
        outcomes = []
        for e in ids:
            if e is None or e < 0:
                outcomes.append('invalid'); continue
            if e in self.gpu:
                outcomes.append('gpu'); continue
            matching = next((s for s in self.slots if s.expert == e), None)
            if matching:
                if matching.state == 'reading':
                    self.count['shared'] += 1
                    outcomes.append('shared')
                elif matching.state == 'ready':
                    outcomes.append('ram')
                else:
                    outcomes.append('fallback'); self.count['fallback'] += 1
                continue
            vacant = next((i for i, s in enumerate(self.slots) if s.state == 'vacant'), None)
            i = vacant if vacant is not None else self.victim(protected)
            self.count['file'] += 1
            if i is None:
                self.count['fallback'] += 1
                outcomes.append('fallback'); continue
            self.slots[i] = Slot(e, 'reading')
            self.reads[e] = i
            outcomes.append('read')
        # Stamp all valid IDs after selection, including GPU hits.
        self.tick += 1
        for e in protected:
            self.stamp[e] = self.tick
        self.check()
        return outcomes

    def begin_extension(self, incoming, outgoing=None):
        assert self.transfer is None and not self.reads
        assert any(s.expert == incoming and s.state == 'ready' for s in self.slots)
        if outgoing is not None:
            assert outgoing in self.gpu
            self.gpu.remove(outgoing)  # claim retires old owner immediately
            self.count['gpu_retired'] += 1
        self.busy = {incoming} | ({outgoing} if outgoing is not None else set())
        self.transfer = ('extension', incoming, outgoing, None)

    def begin_home_swap(self, incoming, outgoing, spare):
        assert self.transfer is None and not self.reads and outgoing in self.gpu
        source = next(i for i, s in enumerate(self.slots) if s.expert == incoming and s.state == 'ready')
        assert self.slots[spare].state == 'vacant' and source != spare
        self.gpu.remove(outgoing)
        self.count['gpu_retired'] += 1
        self.slots[spare] = Slot(outgoing, 'reserved')
        self.busy = {incoming, outgoing}
        self.transfer = ('home', incoming, outgoing, (source, spare))
        self.check()

    def land(self):
        assert self.transfer is not None
        kind, incoming, outgoing, indices = self.transfer
        if kind == 'home':
            source, spare = indices
            assert self.slots[source].expert == incoming and self.slots[source].state == 'ready'
            assert self.slots[spare].expert == outgoing and self.slots[spare].state == 'reserved'
            self.slots[source] = Slot()
            self.slots[spare].state = 'ready'
        else:
            self.count['created'] += 1
        self.gpu.add(incoming)
        self.tick += 1
        self.stamp[incoming] = self.tick
        self.busy.clear()
        self.transfer = None
        self.check()

    def teardown(self):
        self.settle_reads()
        assert self.transfer is None and not self.busy, 'unlanded transfer'
        self.check()
