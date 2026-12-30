#!/usr/bin/env python3
"""T094: validate the complete private file before releasing aggregate counters only."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
import stat
import struct
import sys

sibling = Path(__file__).resolve().parents[1] / 'ista_trace_v2'
sys.path.insert(0, str(sibling if sibling.is_dir() else Path('/v2')))
import decode as v2
from decode import require

EXTRA = struct.Struct('<11Q4I')
SIZES = Counter({6912000:16, 7188480:4, 7649280:13, 8017920:1,
                 8202240:1, 8386560:3, 9123840:1, 9861120:1})


def load(path):
    fd = os.open(path, os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        s = os.fstat(fd)
        require(stat.S_ISREG(s.st_mode) and s.st_uid == os.geteuid() and s.st_mode & 0o077 == 0
                and s.st_nlink == 1, 'private owner-only file required')
        header = f.read(v2.HEADER.size)
        require(len(header) == v2.HEADER.size, 'short header')
        magic, size, n, cap, rejected, checksum, extra = v2.HEADER.unpack(header)
        require((magic, size, cap, extra) == (b'ISTA094\0', v2.SIZE, v2.CAP, EXTRA.size), 'layout mismatch')
        require(not rejected, 'producer rejected event(s) or prediction mismatch')
        require(0 < n <= cap and n % 40 == 0, 'visit count')
        total = n * (size + extra)
        require(s.st_size == len(header) + total + 8, 'file size')
        data = f.read(total)
        require(len(data) == total and f.read(9) == b'END094\r\n', 'footer')
        require(v2.checksum(data) == checksum, 'payload checksum')
        return memoryview(data)[:n*size], memoryview(data)[n*size:]


def rank(counts):
    # T075 refill-145, stable tie order and seed, trained only on request one.
    rng = random.Random(75)
    mirror = []
    for freq in counts:
        ids = list(range(384))
        rng.shuffle(ids)
        ids.sort(key=freq.__getitem__, reverse=True)
        mirror.append(set(ids[:145]))
    return mirror


def summarize(data, extra, timings=()):
    require(len(data)*EXTRA.size == len(extra)*v2.SIZE, 'record pairing')
    train = [Counter() for _ in range(40)]
    units = {}
    request = 0
    totals, test = Counter(), Counter()
    # Compare only adjacent visits of the same layer within the second request.
    prev = {}
    for i, r in enumerate(v2.records(data)):
        require(request < 2 and r['shared'], 'expected two graph verification requests')
        layer, groups = r['layer'], r['groups']
        require(all(g[2] in ('main','ram','mapped','refill_ready','refill_pending') for g in groups), 'unsupported tier')
        fields = EXTRA.unpack_from(extra, i*EXTRA.size)
        reads, mapped, uses, threshold, claimed = fields[:5]
        victims = sum(v << (64*j) for j, v in enumerate(fields[5:11]))
        unit, size, ordinal, vacancies = fields[11:]
        require(ordinal == i+1 and unit in SIZES and units.setdefault(layer, unit) == unit, 'ordinal or layout')
        require(reads == sum(1 << j for j,g in enumerate(groups) if g[2].startswith('refill')) and
                mapped == sum(1 << j for j,g in enumerate(groups) if g[2] == 'mapped'), 'predicted tier mismatch')
        need = {e for j,(e,_,_) in enumerate(groups) if reads >> j & 1}
        require(size == len(need)*unit and victims.bit_count()+vacancies == len(need), 'refill bytes or allocation')
        require(not any(victims >> e & 1 for e,_,_ in groups), 'protected victim')
        require(not (uses & ~reads or threshold & ~uses or claimed & ~threshold), 'promotion order')
        totals.update(visits=1, groups=len(groups), mapped=mapped.bit_count(), blobs=len(need),
                      bytes=size, vacancies=vacancies, victims=victims.bit_count())
        if request == 0:
            train[layer].update(need)
            if r['terminal']:
                mirror = rank(train)
        else:
            test.update(visits=1, refill_visits=bool(need), refill_groups=len(need), wait_ns=r['ns']['wait_ns'])
            if layer in prev:
                prior, lost = prev.pop(layer)
                test.update(adjacent_pairs=1, prior_arrivals=len(prior), prior_victims=lost.bit_count())
                again = False
                for e,_,tier in groups:
                    if e in prior:
                        test['arrival_next_'+tier] += 1
                        again = True
                    if lost >> e & 1:
                        test['victim_next_'+tier] += 1
                test['arrival_again_with_uncovered_refill'] += int(again and not need <= mirror[layer])
            if mapped:
                test['mapped_veto'] += 1
            elif need:
                hits = len(need & mirror[layer])
                if hits == len(need):
                    prev[layer] = (need, victims)
                    test.update(complete=1, complete_groups=hits, complete_bytes=size,
                                complete_rows=sum(g[1] for g in groups if g[0] in need),
                                complete_wait_ns=r['ns']['wait_ns'], zero_wait=not r['ns']['wait_ns'],
                                uses=uses.bit_count(), threshold=threshold.bit_count(), claimed=claimed.bit_count())
                    for slots in (1, 2, 4, 8, 48):
                        if hits <= slots:
                            test[f'fit_{slots}'] += 1
                            test[f'fit_{slots}_wait_ns'] += r['ns']['wait_ns']
                else:
                    test['partial' if hits else 'uncovered'] += 1
        request += int(r['terminal'])
    require(request == 2 and Counter(units.values()) == SIZES, 'request boundaries or ISTA v5 size mix')
    test['last_without_successor'] = len(prev)
    require(test['adjacent_pairs']+len(prev) == test['complete'], 'next visit accounting')
    if timings:
        v2.reconcile(v2.summarize(data), timings)
    return dict(validated=dict(totals), test_refill145=dict(test), timings_matched=bool(timings))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('path')
    ap.add_argument('--timings', nargs=2, metavar=('FIRST','SECOND'))
    args = ap.parse_args()
    try:
        print(json.dumps(summarize(*load(args.path), args.timings), indent=2, sort_keys=True))
    except (ValueError, OSError, RecursionError) as e:
        sys.exit('refused: '+str(e))
