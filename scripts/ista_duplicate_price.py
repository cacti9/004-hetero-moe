"""T314: exhaustive uniform-cap redundant-first price, offline aggregate replay."""
import json
from pathlib import Path
from ista_frozen_ram import tests, simulate, step
from ista_profile_ram import profile, raw
from ista_variable_ram import span
from ista_bypass_screen import metadata, read, visit_data, require

ROOT = Path(__file__).resolve().parents[1]

def reference(state, visit, gpu, copies, clock):
    # Independent literal small-state reference, no card.
    ids = {e for e, _, _ in visit}
    hits = set(state) & ids
    for e in hits: state[e] = clock
    missing = [e for e, _, _ in visit if e not in gpu and e not in state]
    for e in missing:
        candidates = [x for x in state if x not in ids]
        victim = min(candidates, key=lambda x: (x not in copies, state[x], x))
        del state[victim]; state[e] = clock
    return len(ids & gpu), len(hits - gpu), len(missing), 0

def checks():
    tests()
    # Exhaustively compare independent literal implementation over small states,
    # ties, copy sets and ordered visits; enough spare victims in every case.
    from itertools import combinations, permutations, product
    count = 0
    for held in combinations(range(5), 3):
        for stamps in product(range(2), repeat=3):
            for copies_tuple in ((), (0,), (1, 3), (0, 1, 2, 3, 4)):
                copies = set(copies_tuple); gpu = copies
                for ids in permutations(range(5), 2):
                    visit = [(e, 1, None) for e in ids]
                    a = dict(zip(held, stamps)); b = a.copy()
                    x = step(a, visit, gpu, copies, {}, 2, set(), True)
                    y = reference(b, visit, gpu, copies, 2)
                    require(x == y and a == b, 'independent small-state reference')
                    count += 1
    return count

def main():
    n = checks(); orders = profile(); layout, _ = metadata(); blobs = [x[-1] for x in layout]
    old = json.loads((ROOT/'.scratch/T309/aggregate.json').read_text())
    out = {'reference_cases': n, 'runs': {}, 'allocation': {}}
    for cap in range(175, 223):
        out['allocation'][cap] = {'raw': raw([cap]*40, blobs), 'padded': span([cap]*40, blobs)}
    for run in ('T099', 'T073'):
        first, full = read(run, layout); train = visit_data(first); held = visit_data(full, len(first))
        results = out['runs'][run] = {}
        for cap in range(175, 223):
            states = []
            for order in orders:
                state = {e: 0 for e in order[33:33+cap]}
                for i, e in enumerate(order[33:57], 1): state[e] = i
                require(len(state) == cap, 'capacity')
                states.append(state)
            a, clocks = simulate(train, states, orders, {}, blobs, True, [24]*40, True)
            b, _ = simulate(held, states, orders, {}, blobs, True, clocks, True)
            require(b['visits'] == (24920 if run == 'T099' else 57600), 'held visits')
            results[cap] = {'first': dict(a), 'held': dict(b)}
        oldheld = old['runs'][run]['uniform']['redundant']['none']
        require(results[204]['held'] == oldheld, 'T309 exact 204 reconciliation')
    # LRU baselines are independently replayed for 204 and 222, both requests.
    out['lru'] = {}
    for run in ('T099', 'T073'):
        first, full = read(run, layout); train = visit_data(first); held = visit_data(full, len(first))
        out['lru'][run] = {}
        for cap in (204, 222):
            states = []
            for order in orders:
                state = {e: 0 for e in order[33:33+cap]}
                for i, e in enumerate(order[33:57], 1): state[e] = i
                states.append(state)
            a, clocks = simulate(train, states, orders, {}, blobs, False, [24]*40, True)
            b, _ = simulate(held, states, orders, {}, blobs, False, clocks, True)
            out['lru'][run][cap] = {'first': dict(a), 'held': dict(b)}
            if cap == 204: require(dict(b) == old['runs'][run]['uniform']['lru']['none'], 'T309 LRU reconciliation')
    for base in (204, 222):
        passing = [cap for cap in range(175, 223) if all(out['runs'][r][cap]['held'][m] <= out['lru'][r][base]['held'][m] for r in ('T099','T073') for m in ('bytes','active'))]
        require(passing, 'threshold exists')
        smallest = min(passing)
        require(all(any(out['runs'][r][c]['held'][m] > out['lru'][r][base]['held'][m] for r in ('T099','T073') for m in ('bytes','active')) for c in range(175, smallest)), 'independent threshold verification')
        out.setdefault('thresholds', {})[base] = {'smallest': smallest, 'passing': passing}
    print(json.dumps(out, indent=2))

if __name__ == '__main__': main()
