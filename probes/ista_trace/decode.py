#!/usr/bin/env python3
"""Read a T067 trace only after graceful engine exit. No model or GPU dependencies."""
import argparse
import collections
import json
import math
import os
import stat
import struct
import sys

HEADER = struct.Struct('<8s6I')
RECORD = struct.Struct('<13QH6B')
GROUP = struct.Struct('<HBB')
TIERS = ('', 'main', 'peer', 'bus_main', 'bus_peer', 'ram', 'mapped', 'refill_pending', 'refill_ready')
TIMES = ('before_ids', 'ids_ready', 'lookup_begin', 'lookup_end', 'fetched', 'before_cpu', 'published',
         'sum_queued', 'drain_begin', 'drained', 'file_done', 'released', 'wait_ns')
SIZE, CAP = 256, 163840


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def checksum(data):
    word = 2166136261
    for byte in data:
        word = ((word ^ byte) * 16777619) & 0xffffffff
    return word


def load(path):
    fd = os.open(path, os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and info.st_mode & 0o077 == 0,
                'expected a private owner-only regular file')
        head = f.read(HEADER.size)
        require(len(head) == HEADER.size, 'short header')
        magic, size, n, cap, rejected, check, reserved = HEADER.unpack(head)
        require((magic, size, cap, reserved) == (b'ISTA067\0', SIZE, CAP, 0), 'unknown trace layout')
        require(not rejected, f'{rejected} rejected events (overflow or unsupported run)')
        require(0 < n <= cap and n % 40 == 0, 'empty or incomplete windows')
        require(info.st_size == HEADER.size + size*n + 8, 'size mismatch')
        data = f.read(size*n)
        require(len(data) == size*n and f.read(9) == b'END067\r\n', 'missing footer')
        require(checksum(data) == check, 'payload corruption')
    return data


def records(data):
    prev = 0
    rows = 0
    for i in range(len(data)//SIZE):
        pos = i*SIZE
        fields = RECORD.unpack_from(data, pos)
        times = fields[:13]
        window, accepted, emitted, layer, t, n, flags = fields[13:]
        require((window, layer) == divmod(i, 40), f'out of order at {i}')
        if layer == 0:
            rows = t
        require(t == rows and 1 <= t <= 6 and 6 <= n <= 6*t, f'geometry at {i}')
        require(flags < 32 and bool(flags & 1) == (t > 1), f'path at {i}')
        if layer == 39:
            require(accepted < t and 1 <= emitted <= accepted+1, f'acceptance at {i}')
        else:
            require(not (accepted or emitted), f'early emission at {i}')
        require(times[0] >= prev and times[0] > 0 and all(x <= y for x, y in zip(times[:11], times[1:12])),
                f'clock at {i}')
        prev = times[11]
        require(times[12] <= times[10]-times[9], f'read wait at {i}')
        groups = []
        seen = set()
        off = pos+RECORD.size
        for j in range(n):
            expert, count, tier = GROUP.unpack_from(data, off+j*GROUP.size)
            require(expert < 384 and expert not in seen and 1 <= count <= t and 0 < tier < len(TIERS),
                    f'group at {i}:{j}')
            seen.add(expert)
            groups.append((expert, count, TIERS[tier]))
        require(sum(g[1] for g in groups) == t*6 and not any(data[off+n*4:pos+SIZE]), f'row sum or padding at {i}')
        owners = {g[2] for g in groups}
        peer = bool(owners & {'peer', 'bus_peer'})
        cpu = bool(owners & set(TIERS[5:]))
        require(not times[12] or 'refill_pending' in owners, f'wait without pending file at {i}')
        host, direct, deferred, shared = (bool(flags & bit) for bit in (2, 4, 8, 16))
        require(host == (cpu or (peer and not direct)) and (not direct or (peer and not cpu)) and
                (not deferred or (direct and shared and layer != 39)), f'join at {i}')
        yield dict(window=window, layer=layer, rows=t, accepted=accepted, emitted=emitted,
                   host_join=host, peer_join=direct, deferred=deferred, shared=shared,
                   ns=dict(zip(TIMES, times)), groups=groups)


def summarize(data):
    tiers = collections.Counter()
    tier_rows = collections.Counter()
    cpu_hist = collections.Counter()
    waits = collections.defaultdict(list)
    emitted = accepted = offered = 0
    for r in records(data):
        if r['layer'] == 39:
            offered += r['rows'] - 1
            emitted += r['emitted']
            accepted += r['accepted']
        cpu = 0
        for _, count, tier in r['groups']:
            tiers[tier] += 1
            tier_rows[tier] += count
            cpu += tier in TIERS[5:]
        cpu_hist[cpu] += 1
        ts = r['ns']
        for key, a, b in [('id_wait', 'before_ids', 'ids_ready'), ('lookup', 'lookup_begin', 'lookup_end'),
                          ('cpu_start_call_region', 'before_cpu', 'published'), ('cpu_join_region', 'drain_begin', 'drained'),
                          ('file_region', 'drained', 'file_done'), ('fetch_end_to_release_site', 'fetched', 'released')]:
            waits[key].append(ts[b]-ts[a])
        waits['wait_one'].append(ts['wait_ns'])
    def stats(values):
        values.sort()
        return [values[math.ceil(len(values)*q/100)-1]/1000 for q in (50, 95, 99)]
    return dict(windows=len(data)//(40*SIZE), offered=offered, accepted=accepted, emitted=emitted,
                groups=tiers, assignments=tier_rows, cpu_groups_per_visit_hist=cpu_hist,
                all_visits_us_p50_p95_p99={name: stats(values) for name, values in waits.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace')
    parser.add_argument('--jsonl', action='store_true', help='emit validated records to stdout instead of summary')
    args = parser.parse_args()
    try:
        data = load(args.trace)
        summary = summarize(data)  # validate the whole file before any JSONL leaves
    except (OSError, ValueError) as err:
        sys.exit(f'refused: {err}')
    if args.jsonl:
        for event in records(data):
            print(json.dumps(event, separators=(',', ':')))
    else:
        print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
