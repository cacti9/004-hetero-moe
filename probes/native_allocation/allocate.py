"""T171: deterministic toy placement, standard library only. No model inputs."""
from itertools import product
from math import exp, prod

# I=IQ, M=MXFP4, digits=TT BFPw_B, one exclusive copy per pair.
OPTIONS = 'IM248'
N = 5120 * 2304
IQ = tuple(N // 256 * (100 + down) for down in (50, 66) for _ in range(3))
MX = 3 * (N // 32) * 17
TT = {str(w): 3 * (N // 1024) * (64 + 128 * w) for w in (2, 4, 8)}
LOSS = ((17, 0, 14, 6, 1), (14, 0, 10, 4, 1), (10, 0, 8, 3, 1),
        (20, 0, 15, 8, 2), (16, 0, 11, 5, 2), (11, 0, 7, 3, 1))
BASE = 'I' * len(LOSS)
# Each visit is (offset into pair list, group lengths for this layer).
VISITS = ((0, (2, 1, 0)), (0, (4, 3, 2)), (0, (0, 1, 2)),
          (3, (2, 2, 1)), (3, (3, 0, 1)), (3, (1, 4, 3)))
ROWS = dict(zip(OPTIONS, (0, 2, 1, 2, 3)))
START = dict(zip(OPTIONS, (0, 8, 6, 9, 12)))
CASES = {'tight': (56, 20, 24, 85), 'middle': (58, 39, 32, 120),
         'wide': (66, 48, 40, 165)}


def limits(case):
    *mib, work = CASES[case]
    return tuple(x << 20 for x in mib) + (work,)


def payload(i, c):
    if c in 'IM':
        return (IQ[i] if c == 'I' else MX, 0, 0)
    return (0, TT[c], 0) if i < 3 else (0, 0, TT[c])


def score(plan, separate=False):
    """Return integer loss and resources (GPU, TT0, TT1, work)."""
    if len(plan) != len(BASE) or any(c not in OPTIONS for c in plan):
        raise ValueError('bad plan')
    loss = sum(row[OPTIONS.index(c)] for row, c in zip(LOSS, plan))
    cards = tuple(map(sum, zip(*(payload(i, c) for i, c in enumerate(plan)))))
    work = 0
    for offset, lengths in VISITS:
        active = []
        for j, n in enumerate(lengths):
            if n:
                c = plan[offset + j]
                work += n * ROWS[c]
                active.append(c)
        work += sum(START[c] for c in (active if separate else sorted(set(active))))
    return loss, cards + (work,)


def fits(cost, cap):
    return len(cost) == len(cap) and all(x <= y for x, y in zip(cost, cap))


def exact(cap, separate=False):
    feasible = []
    for plan in product(OPTIONS, repeat=len(BASE)):
        loss, cost = score(plan, separate)
        if fits(cost, cap):
            feasible.append((loss, ''.join(plan)))
    return min(feasible)[1] if feasible else None


def expectation(p):
    """Multilinear extension under independent categorical choices."""
    loss, cost = 0., [0.] * 4
    for i, row in enumerate(p):
        for k, c in enumerate(OPTIONS):
            loss += row[k] * LOSS[i][k]
            for a, x in enumerate(payload(i, c)):
                cost[a] += row[k] * x
    for offset, lengths in VISITS:
        for k, c in enumerate(OPTIONS):
            miss = prod(1 - p[offset+j][k] for j, n in enumerate(lengths) if n)
            cost[3] += START[c] * (1 - miss)
            cost[3] += ROWS[c] * sum(n * p[offset+j][k] for j, n in enumerate(lengths))
    return loss, tuple(cost)


def softmax(values):
    weights = [exp(x - max(values)) for x in values]
    return [x / sum(weights) for x in weights]


def relax(cap, steps=400):
    """Damped parallel entropy best responses and projected resource prices."""
    if not fits(score(BASE)[1], cap) or min(cap) <= 0:
        raise ValueError('need positive caps admitting the IQ seed')
    p = [[1., 0., 0., 0., 0.] for _ in BASE]
    best, best_loss = p, score(BASE)[0]
    prices = [0.] * 4
    for t in range(steps):
        new = []
        for i, row in enumerate(p):
            logits = []
            for k, c in enumerate(OPTIONS):
                work = 0.
                for off, lengths in VISITS:
                    if not (off <= i < off + len(lengths) and lengths[i-off]):
                        continue
                    alone = prod(1 - p[off+j][k] for j, n in enumerate(lengths)
                                 if n and off+j != i)
                    work += lengths[i-off] * ROWS[c] + START[c] * alone
                marginal = payload(i, c) + (work,)
                price = sum(a*x/b for a, x, b in zip(prices, marginal, cap))
                logits.append(-(LOSS[i][k] + price) / (2 - 1.6*t/steps))
            new.append([.8*x + .2*y for x, y in zip(row, softmax(logits))])
        p = new
        loss, cost = expectation(p)
        prices = [max(0., a + 4*(x/b - 1)) for a, x, b in zip(prices, cost, cap)]
        if fits(cost, cap) and loss < best_loss:
            best, best_loss = p, loss
    return best


def mode(p):
    return ''.join(OPTIONS[row.index(max(row))] for row in p)


def harden(p, cap):
    """Accept likely moves from IQ, then steepest feasible single-pair descent."""
    plan = BASE
    if not fits(score(plan)[1], cap):
        raise ValueError('infeasible seed')
    order = sorted((-max(row), i, c) for i, (row, c) in enumerate(zip(p, mode(p))))
    for _, i, c in order:
        trial = plan[:i] + c + plan[i+1:]
        if fits(score(trial)[1], cap):
            plan = trial
    while True:
        best = (score(plan)[0], plan)
        for i in range(len(plan)):
            for c in OPTIONS:
                trial = plan[:i] + c + plan[i+1:]
                loss, cost = score(trial)
                if fits(cost, cap):
                    best = min(best, (loss, trial))
        if best[1] == plan:
            return plan
        plan = best[1]


if __name__ == '__main__':
    for case in CASES:
        cap = limits(case)
        p = relax(cap)
        print(case, cap, 'expected', expectation(p))
        for name, plan in [('exact', exact(cap)), ('separable', exact(cap, True)),
                           ('mode', mode(p)), ('safe', harden(p, cap))]:
            loss, cost = score(plan)
            print(name, plan, loss, cost, 'singleton', score(plan, True)[1][-1],
                  'fits', fits(cost, cap))
