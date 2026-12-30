"""Synthetic metadata witness; not an implementation of ExpertTier."""

class Invalid(ValueError): pass
class Busy(RuntimeError): pass

class Layer:
    def __init__(self, cap, n):
        if not 0 < cap < n: raise Invalid('cap')
        self.cap, self.n = cap, n
        self.ram = {i: i for i in range(cap)}
        self.spare = cap
        self.vacant = []
        self.stamp = [0] * n
        self.tick = 0
        self.reads = {}  # expert -> pending/ready/failed
        self.gpu = {}    # slot -> expert, primary only in this witness
        self.pending = None
        self.alive = True
        self.check()

    def check(self):
        if not self.alive: raise Invalid('closed')
        if any(not 0 <= e < self.n for e in self.ram): raise Invalid('expert')
        places = list(self.ram.values()) + self.vacant
        if self.spare is not None: places.append(self.spare)
        if self.pending is not None: places.append(self.pending[2])
        if any(not 0 <= s <= self.cap for s in places): raise Invalid('layer slot bound')
        if len(set(places)) != len(places): raise Invalid('slot alias')
        if set(places) != set(range(self.cap + 1)): raise Invalid('lost slot')
        if set(self.ram) & set(self.gpu.values()): raise Invalid('home overlap')
        if len(set(self.gpu.values())) != len(self.gpu): raise Invalid('gpu alias')

    def seed_gpu(self, slot, expert):
        if expert in self.ram or expert in self.gpu.values() or slot in self.gpu or not 0 <= expert < self.n: raise Invalid('gpu seed')
        self.gpu[slot] = expert
        self.check()

    def await_reads(self):
        if any(x == 'pending' for x in self.reads.values()): raise Busy('reads pending')
        failed = False
        for e, state in self.reads.items():
            if state == 'failed':
                self.vacant.append(self.ram.pop(e)); failed = True
        self.reads.clear(); self.check()
        return not failed

    def lookup(self, ids):
        if not self.alive or any(not isinstance(e, int) or not 0 <= e < self.n for e in ids): raise Invalid('ids')
        if self.pending: raise Busy('land first')
        if not self.await_reads(): return None
        protected = set(ids); submitted = {}; result = []
        for e in ids:
            if e in submitted:
                result.append(('reading', submitted[e])); continue
            if e in self.ram or e in self.gpu.values():
                result.append(('hit', e)); continue
            if self.vacant: slot = self.vacant.pop()
            else:
                candidates = [v for v in self.ram if v not in protected]
                if not candidates:
                    result.append(('bypass', e)); continue
                victim = min(candidates, key=lambda v: (self.stamp[v], v))
                slot = self.ram.pop(victim)
            self.ram[e] = slot; self.reads[e] = 'pending'
            submitted[e] = len(submitted); result.append(('reading', submitted[e]))
        self.tick += 1
        for e in ids: self.stamp[e] = self.tick
        self.check(); return result

    def complete(self, expert, success):
        if self.reads.get(expert) != 'pending': raise Invalid('not pending')
        self.reads[expert] = 'ready' if success else 'failed'

    def claim_home(self, slot, incoming):
        if self.reads or self.pending: raise Busy('unsettled')
        if self.spare is None or slot not in self.gpu or incoming not in self.ram: raise Invalid('claim')
        out = self.gpu.pop(slot); place = self.spare; self.spare = None
        self.pending = (slot, out, place, incoming)
        self.check()

    def land(self):
        if not self.pending: raise Invalid('no claim')
        slot, out, place, incoming = self.pending
        self.gpu[slot] = incoming
        self.spare = self.ram.pop(incoming); self.ram[out] = place
        self.pending = None; self.check()

    def forget_use(self):
        # Deliberately does not reset residency/stamps; usage counters omitted.
        self.check()

    def close(self):
        if self.reads or self.pending: raise Busy('drain before teardown')
        self.check(); self.alive = False
