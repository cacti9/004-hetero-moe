"""Single command owner; calls are atomic events, not a thread-safe executor."""
from dataclasses import dataclass
from math import isfinite
from struct import Struct

K, N, MAIN = 6, 384, 31
BLOB, PAGE = 6_912_000, 2 << 20
RECORD = Struct('<d')  # synthetic expert: scalar gain on a two-component row


def span(cap):
    return ((cap + 1) * BLOB + PAGE - 1) // PAGE * PAGE


@dataclass(frozen=True)
class Layer:
    rank: tuple
    tt: int
    baseline: int = 222

    def __post_init__(self):
        if (type(self.rank) is not tuple or len(self.rank) != N or
                any(type(e) is not int for e in self.rank) or set(self.rank) != set(range(N)) or
                type(self.baseline) is not int or not 0 <= self.baseline <= N - MAIN or
                type(self.tt) is not int or self.tt and not N - MAIN - self.baseline <= self.tt <= N - MAIN):
            raise ValueError('bad ranking, count or attempted growth')

    @property
    def cap(self):
        return N - MAIN - self.tt if self.tt else self.baseline

    def home(self, e):
        r = self.rank.index(e)
        if r < MAIN:
            return 'main'
        if r < MAIN + self.cap:
            return 'ram'
        return 'tt' if self.tt else 'file'


def check_budget(plan, capacities, extras=0):
    """Check every padded span AND total reserved relief, including later tiers."""
    expected = tuple(span(p.cap) for p in plan)
    old = sum(span(p.baseline) for p in plan)
    relief = old - sum(expected)
    if tuple(capacities) != expected or extras < 0 or sum(expected) + extras > old - relief:
        raise ValueError('allocation differs from frozen envelope')
    return relief


def vector(v):
    v = tuple(v)
    if len(v) != 2 or not all(isfinite(x) for x in v):
        raise ValueError('invalid row')
    return v


@dataclass(frozen=True)
class Job:
    epoch: int
    layer: int
    expert: int
    rows: tuple  # immutable (destination, copied activation) pairs, no router weights


def compute(job, gain):
    return tuple((r, tuple(gain * x for x in a)) for r, a in job.rows)


class Scheduler:
    """One active visit, one outstanding TT batch (possibly quarantined)."""
    def __init__(self, layers, file, credits=48):
        self.plan = tuple(layers)
        self.reserved = check_budget(self.plan, [span(p.cap) for p in self.plan])
        self.file = file
        self.credits = credits
        self.epoch = self.clock = self.reads = self.releases = 0
        self.active = self.lease = None
        self.failed = False
        self.slabs = []
        for l, p in enumerate(self.plan):
            slab = bytearray((p.cap + 1) * RECORD.size)
            self.slabs.append(memoryview(slab))  # fixed size; last place reserved
            for i, e in enumerate(p.rank[MAIN:MAIN + p.cap]):
                self._read(l, e, self.slabs[l][i*RECORD.size:(i+1)*RECORD.size])

    def _read(self, layer, e, dst):
        self.file.seek((N * layer + e) * RECORD.size)
        if self.file.readinto(dst) != RECORD.size:
            raise OSError('short synthetic expert')

    def begin(self, layer, routes, inputs, shared, deadline):
        if self.failed or self.active is not None:
            raise RuntimeError('session invalid or join outstanding')
        if type(deadline) is not int:
            raise ValueError('expected integer deadline')
        if type(layer) is not int or not 0 <= layer < len(self.plan) or not self.plan[layer].tt:
            raise ValueError('not an exclusive layer; leave unchanged layers to stock')
        p = self.plan[layer]
        x = tuple(map(vector, inputs))
        add = tuple(map(vector, shared))
        if not 1 <= len(x) <= 8 or len(add) != len(x) or len(routes) != len(x):
            raise ValueError('bad window')
        weights, groups = [], {}
        for t, top in enumerate(routes):
            seen = set()
            if len(top) != K:
                raise ValueError('bad K')
            for e, w in top:
                if type(e) is not int or not 0 <= e < N or e in seen or not isfinite(w):
                    raise ValueError('bad route')
                seen.add(e)
                groups.setdefault(e, []).append((len(weights), x[t]))
                weights.append(w)
        self.epoch += 1
        self.active = self.epoch
        self.weights, self.add, self.deadline = weights, add, deadline
        self.stock, self.remote, self.received = {}, {}, {}
        for e, rows in groups.items():
            job = Job(self.epoch, layer, e, tuple(rows))
            (self.remote if p.home(e) == 'tt' else self.stock)[e] = job
        self.mode = 'native'
        if self.remote:
            if self.lease is not None or len(self.remote) > self.credits or self.clock >= deadline:
                self.mode = 'file'
            else:
                self.mode = 'pending'
                self.lease = self.epoch
                return tuple(self.remote.values())
        return ()

    def _revoke(self):
        self.mode = 'file'
        self.received.clear()  # lease stays occupied until explicit worker fence

    def tick(self, now):
        if type(now) is not int or now < self.clock:
            raise ValueError('clock reversed')
        self.clock = now
        if self.active and self.mode == 'pending' and now >= self.deadline:
            self._revoke()

    def drain(self, epoch):
        """Trusted fence: all worker reads/writes and notifications retired."""
        if epoch is not None and self.lease == epoch:
            if self.active == epoch and self.mode == 'pending':
                self._revoke()  # missing completions
            self.lease = None

    def complete(self, job, result, now):
        self.tick(now)
        if job.epoch != self.active or self.mode != 'pending':
            return False
        if self.remote.get(job.expert) != job or job.expert in self.received:
            self._revoke()
            return False
        try:
            if len(result) != len(job.rows):
                raise ValueError
            rows = tuple((r, vector(a)) for r, a in result)
            if any(type(r) is not int for r, _ in rows) or tuple(r for r, _ in rows) != tuple(r for r, _ in job.rows):
                raise ValueError
        except (ValueError, TypeError, OverflowError):
            self._revoke()
            return False
        self.received[job.expert] = rows
        if len(self.received) == len(self.remote):
            self.mode = 'tt'  # whole set immutable; timer loses after this point
        return True

    def _stock(self, j):
        p = self.plan[j.layer]
        slab = self.slabs[j.layer]
        home = p.home(j.expert)
        if home == 'main':
            gain = N * j.layer + j.expert + 1  # synthetic resident GPU oracle
        else:
            if home == 'ram':
                slot = p.rank.index(j.expert) - MAIN
            else:
                slot = p.cap
                self._read(j.layer, j.expert, slab[slot * RECORD.size:])
                self.reads += 1
            gain, = RECORD.unpack_from(slab, slot * RECORD.size)
        return compute(j, gain)  # synchronous drain before next overwrite

    def join(self, epoch, now):
        if self.active is None or self.active != epoch:
            raise RuntimeError('stale or repeated join')
        self.tick(now)
        if self.mode == 'pending':
            return None
        try:
            scatter = {}
            for jobs in (self.stock, self.remote):
                for e, j in jobs.items():
                    rows = self.received[e] if e in self.received else self._stock(j)
                    for r, v in rows:
                        if r in scatter:
                            raise ValueError('duplicate destination')
                        scatter[r] = vector(v)
            if set(scatter) != set(range(len(self.weights))):
                raise ValueError('missing destination')
            out = []
            for t, add in enumerate(self.add):
                acc = [0., 0.]
                for r in range(t*K, (t+1)*K):
                    for d in range(2):
                        acc[d] += self.weights[r] * scatter[r][d]
                out.append(vector(a + b for a, b in zip(acc, add)))
            return tuple(out)
        except Exception:
            self.failed = True
            raise
        finally:
            self.releases += 1
            self.active = None
            self.received.clear()
