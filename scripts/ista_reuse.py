"""T102: stock RAM-use histories and a no-victim-credit sensitivity. No per-ID output."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'probes/ista_shadow'))
import analyze as shadow
from analyze import require


@dataclass
class Visit:
    tier: dict
    reads: set
    victims: set
    unit: int
    wait: int
    lookup: int
    done: int
    next_gap_us: int = -1


def history():
    root = ROOT / '.scratch/T099'
    base = root / 'on'
    data, extra = shadow.load(base / 'trace/ista-shadow.bin')
    summary = shadow.summarize(data, extra, [base / 'first.jsonl', base / 'second.jsonl'])
    require(summary == json.loads((root / 'summary.json').read_text()) and summary['timings_matched'], 'T099 reconciliation')
    require(not summary['validated']['mapped'] and not summary['validated']['vacancies'], 'unsupported fallback')
    train = [Counter() for _ in range(40)]
    layers = [[] for _ in train]
    req = 0
    prev = None
    for i, r in enumerate(shadow.v2.records(data)):
        layer = r['layer']
        tier = {e: ('read' if kind.startswith('refill') else kind) for e, _, kind in r['groups']}
        reads = {e for e in tier if tier[e] == 'read'}
        if not req:
            train[layer].update(reads)
        else:
            fields = shadow.EXTRA.unpack_from(extra, i*shadow.EXTRA.size)
            victims = set()
            for j, word in enumerate(fields[5:11]):
                while word:
                    victims.add(j*64 + (word & -word).bit_length()-1)
                    word &= word-1
            require(len(victims) == len(reads), 'victims')
            t = r['ns']
            if prev is not None:
                prev.next_gap_us = (t['lookup_begin']-prev.done)//1000
                require(prev.next_gap_us >= 0, 'lookup progress')
            prev = Visit(tier, reads, victims, fields[11], t['wait_ns'], t['lookup_begin'], t['file_done'])
            layers[layer].append(prev)
        req += int(r['terminal'])
    require(req == 2 and all(len(layer) == 623 for layer in layers), 'test split')
    # Match T094/T075: same independent per-layer ordering, using one deterministic RNG stream.
    rng, ranks = random.Random(75), []
    for freq in train:
        ids = list(range(384))
        rng.shuffle(ids)
        ranks.append(sorted(ids, key=freq.__getitem__, reverse=True))
    require([set(x[:145]) for x in ranks] == shadow.rank(train), 'tie order')
    return layers, ranks, summary['test_refill145']


def quantiles(x):
    if not x:
        return {}
    s = sorted(x)
    return {str(q): s[math.ceil(len(s)*q/100)-1] for q in (50,90,95,99,100)}


def complete(v, mirror, cap):
    return bool(v.reads) and len(v.reads) <= cap and v.reads <= mirror


def empirical(layers, mirrors, cap):
    counts = Counter()
    stats = defaultdict(list)
    horizons = {h: Counter() for h in [1, 4, 8, 16, 32, 64, 128]}
    for visits, mirror in zip(layers, mirrors):
        # Future routes in ascending order by expert, and first later RAM victim per ID.
        future, evict = defaultdict(list), {}
        end = len(visits)
        for i in reversed(range(end)):
            v = visits[i]
            if complete(v, mirror, cap):
                counts.update(visits=1, groups=len(v.reads), wait_ns=v.wait, bytes=v.unit*len(v.reads))
                if v.next_gap_us >= 0:
                    stats['next_lookup_us_from_file_done'].append(v.next_gap_us)
                for label, ids in [('arrival',v.reads),('victim',v.victims)]:
                    for e in ids:
                        nxt = future[e][-1] if future[e] else end
                        kind = visits[nxt].tier[e] if nxt < end else 'censored'
                        counts[label+'_first_'+kind] += 1
                        if nxt < end:
                            stats[label+'_first_gap'].append(nxt-i)
                            if kind == 'read':
                                counts[label+'_first_read_bytes'] += v.unit
                        for h, bucket in horizons.items():
                            if end-i-1 >= h:  # same at-risk denominator for arrivals and victims, no short tails
                                if label == 'arrival':
                                    bucket['eligible'] += 1
                                if nxt-i <= h:
                                    bucket[label+'_first_'+kind] += 1
                        if label != 'arrival':
                            continue
                        stop = evict.get(e, end)
                        reason = 'evicted' if stop < end else 'end'
                        ram = []
                        for j in reversed(future[e]):
                            if j >= stop:
                                break
                            if visits[j].tier[e] != 'ram':
                                reason, stop = visits[j].tier[e], j
                                break
                            ram.append(j)
                        counts['stop_'+reason] += 1
                        counts['ram_hits'] += len(ram)
                        stats['ram_hits_per_arrival'].append(len(ram))
                        if not ram:
                            counts['no_ram_'+reason] += 1
                        else:
                            counts.update(reused=1, repeated_ge2=len(ram)>=2, repeated_ge5=len(ram)>=5,
                                          reused_bytes=v.unit, last_after_32=ram[-1]-i>32)
                            stats['last_ram_gap'].append(ram[-1]-i)
                            stats['first_ram_gap'].append(ram[0]-i)
                            gap = visits[ram[0]].lookup-v.done
                            stats['first_ram_ms_from_file_done'].append(round(gap/1e6,3))
                            for ms in (10, 50, 100, 500):
                                counts[f'first_ram_under_{ms}ms'] += gap < ms*1000000
                            u = visits[ram[0]]
                            key = ('alone' if not u.reads else 'uncovered' if not u.reads <= mirror
                                   else 'over_cap' if len(u.reads)+1 > cap else 'fits')
                            counts['first_ram_'+key] += 1
            for e in v.tier:
                future[e].append(i)
            for e in v.victims:
                evict[e] = i
    require(counts['groups'] == counts['reused']+sum(counts['no_ram_'+x] for x in ('evicted','end','main','read')), 'episodes')
    return dict(observed=counts, horizons=horizons, nearest_rank={k: quantiles(x) for k,x in stats.items()})


def exposure(layers, mirrors, cap, bound):
    """Count only missing arrivals during their stock RAM episodes. No victim benefit or re-ranking."""
    c, delayed = Counter(), []
    for visits, mirror in zip(layers, mirrors):
        absent = {}  # TT service counts since the observed fill would have been skipped
        start = {}
        for i, v in enumerate(visits):
            for e in v.victims:
                if absent.pop(e, None):
                    c['stop_victim'] += 1
            for e, kind in v.tier.items():
                if kind != 'ram' and absent.pop(e, None):
                    c['stop_'+kind] += 1
            repeats = absent.keys() & v.tier.keys()
            need = v.reads | repeats
            if not need:
                continue
            eligible = complete(v, mirror, cap)
            reason = ('uncovered' if not need <= mirror else 'cap' if len(need)>cap else
                      'bound' if bound and any(absent[e]>=bound for e in repeats) else '')
            if not reason:
                c.update(tt_visits=1, originals=len(v.reads), extra_tt=len(repeats),
                         tt_groups=len(need), skipped_bytes=len(v.reads)*v.unit,
                         repeat_only_visits=not v.reads, mixed_tt_visits=bool(repeats and v.reads),
                         original_visits=bool(v.reads), original_wait_ns=v.wait)
                for e in need:
                    if e not in absent:
                        start[e] = i
                    absent[e] = absent.get(e,0)+1
            elif repeats:
                c.update(shifted=len(repeats), shifted_bytes=len(repeats)*v.unit,
                         shift_visits=1, new_read_visits=not v.reads, joined_read_visits=bool(v.reads),
                         displaced_candidates=eligible, displaced_groups=len(v.reads) if eligible else 0)
                c['shift_'+reason] += len(repeats)
                for e in repeats:
                    delayed.append(i-start[e])
                    del absent[e]
        c['stop_end'] += len(absent)
    require(c['originals'] == c['shifted'] + sum(c['stop_'+k] for k in ('victim','main','read','end')), 'charge balance')
    c['unshifted_bytes'] = c['skipped_bytes'] - c['shifted_bytes']
    c['shift_gap'] = quantiles(delayed)
    c['tt_median_proxy_ms'] = [round(c['tt_groups']*us/1000,2) for us in (271.583,288.373)]
    return c


def main():
    layers, ranks, check = history()
    out = {}
    for width in (145,80):
        mirror = [set(x[:width]) for x in ranks]
        for cap in (1,2):
            result = empirical(layers, mirror, cap)
            o = result['observed']
            if width == 145:
                require(o['visits'] == check[f'fit_{cap}'] and o['wait_ns'] == check[f'fit_{cap}_wait_ns'], 'coverage')
            for name, bound in [('bypass',0),('fill_on_second',1),('fill_on_third',2)]:
                c = exposure(layers, mirror, cap, bound)
                require(c['originals'] + c['displaced_groups'] == o['groups'] and
                        c['original_visits'] + c['displaced_candidates'] == o['visits'], 'denial balance')
                result[name] = c
            out[f'{width}/{cap}'] = result
    print(json.dumps(out,indent=2))


if __name__ == '__main__':
    main()
