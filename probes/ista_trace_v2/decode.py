#!/usr/bin/env python3
"""Read a T071 v2 trace only after graceful engine exit. No model or GPU dependencies."""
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
SIZE, CAP = 312, 163840
TAIL = struct.Struct('<II')
assert RECORD.size + GROUP.size*48 + TAIL.size == SIZE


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
        require((magic, size, cap, reserved) == (b'ISTA071\0', SIZE, CAP, 0), 'unknown trace layout')
        require(not rejected, f'{rejected} rejected events (overflow or unsupported run)')
        require(0 < n <= cap and n % 40 == 0, 'empty or incomplete windows')
        require(info.st_size == HEADER.size + size*n + 8, 'size mismatch')
        data = f.read(size*n)
        require(len(data) == size*n and f.read(9) == b'END071\r\n', 'missing footer')
        require(checksum(data) == check, 'payload corruption')
    return data


def records(data):
    prev = 0
    rows = ordinal = produced = 0
    require(0 < len(data) <= CAP*SIZE and not len(data) % (SIZE*40), 'incomplete windows')
    for i in range(len(data)//SIZE):
        pos = i*SIZE
        fields = RECORD.unpack_from(data, pos)
        times = fields[:13]
        window, accepted, emitted, layer, t, n, flags = fields[13:]
        require((window, layer) == divmod(i, 40), f'out of order at {i}')
        if layer == 0:
            rows = t
        require(t == rows and 1 <= t <= 8 and 6 <= n <= 6*t, f'geometry at {i}')
        require(flags < 64 and bool(flags & 1) == (t > 1), f'path at {i}')
        terminal = bool(flags & 32)
        request_window, sent0 = TAIL.unpack_from(data, pos+SIZE-TAIL.size)
        if layer == 39:
            require(accepted < t and 1 <= emitted <= accepted+1 and (terminal or emitted == accepted+1),
                    f'acceptance at {i}')
            require(request_window == ordinal+1 and (sent0 == produced if ordinal else sent0 in (0, 1)),
                    f'request continuity at {i}')
            ordinal = 0 if terminal else request_window
            produced = sent0 + emitted
        else:
            require(not (accepted or emitted or request_window or sent0 or terminal), f'early emission at {i}')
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
        require(sum(g[1] for g in groups) == t*6 and not any(data[off+n*4:pos+SIZE-TAIL.size]), f'row sum or padding at {i}')
        owners = {g[2] for g in groups}
        peer = bool(owners & {'peer', 'bus_peer'})
        cpu = bool(owners & set(TIERS[5:]))
        require(not times[12] or 'refill_pending' in owners, f'wait without pending file at {i}')
        host, direct, deferred, shared = (bool(flags & bit) for bit in (2, 4, 8, 16))
        require(host == (cpu or (peer and not direct)) and (not direct or (peer and not cpu)) and
                (not deferred or (direct and shared and layer != 39)), f'join at {i}')
        yield dict(window=window, layer=layer, rows=t, accepted=accepted, emitted=emitted,
                   host_join=host, peer_join=direct, deferred=deferred, shared=shared,
                   ns=dict(zip(TIMES, times)), groups=groups, terminal=terminal,
                   request_window=request_window, produced_before=sent0)
    require(ordinal == 0, 'missing request end')


def summarize(data):
    tiers = collections.Counter()
    tier_rows = collections.Counter()
    cpu_hist = collections.Counter()
    waits = collections.defaultdict(list)
    emitted = accepted = offered = 0
    widths = collections.Counter()
    requests = []
    for r in records(data):
        if r['layer'] == 39:
            widths[r['rows']] += 1
            if r['request_window'] == 1:
                req = dict(windows=0, admission=r['produced_before'], offered=0, emitted=0, accepted=0)
                requests.append(req)
            req['windows'] += 1
            req['offered'] += r['rows'] - 1
            req['emitted'] += r['emitted']
            req['accepted'] += r['accepted']
            if r['terminal']:
                req['generated'] = req['emitted'] + req['admission']
                req['clipped'] = req['windows'] + req['accepted'] - req['emitted']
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
                widths=widths, requests=requests, groups=tiers, assignments=tier_rows, cpu_groups_per_visit_hist=cpu_hist,
                all_visits_us_p50_p95_p99={name: stats(values) for name, values in waits.items()})


def reconcile(summary, paths):
    """One HTTP stream per file, chronological order, no pass merging."""
    require(len(paths) == len(summary['requests']), 'server request count mismatch')
    for idx, (req, path) in enumerate(zip(summary['requests'], paths), 1):
        fd = os.open(path, os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as f:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and info.st_size <= 1048576,
                    f'expected an owned small timing file at request {idx}')
            raw = f.read(1048577)
            require(len(raw) == info.st_size, f'unstable timing file at request {idx}')
        streams = [d for d in map(json.loads, raw.splitlines()) if isinstance(d, dict) and d.get('kind') == 'stream']
        require(len(streams) == 1 and streams[0].get('ok') is True and
                streams[0].get('finish_reason') == 'length', f'unexpected stream at request {idx}')
        timings = streams[0].get('server_timings')
        require(isinstance(timings, dict), f'missing server timings at request {idx}')
        for key, field in [('decode_windows', 'windows'), ('draft_n', 'offered'), ('draft_n_accepted', 'accepted'),
                           ('predicted_n', 'generated'), ('decode_window_tokens', 'generated')]:
            require(type(timings.get(key)) is int and timings[key] == req[field], f'{key} mismatch at request {idx}')
    summary['server_counters_matched'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace')
    parser.add_argument('--jsonl', action='store_true', help='emit validated records to stdout instead of summary')
    parser.add_argument('--timings', metavar='JSONL', action='append',
                        help='require exact per-request server counters, repeat in chronological order')
    args = parser.parse_args()
    try:
        data = load(args.trace)
        summary = summarize(data)  # validate the whole file before any JSONL leaves
        if args.timings:
            reconcile(summary, args.timings)
    except (OSError, ValueError, RecursionError) as err:
        sys.exit(f'refused: {err}')
    if args.jsonl:
        for event in records(data):
            print(json.dumps(event, separators=(',', ':')))
    else:
        print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
