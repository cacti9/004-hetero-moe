#!/usr/bin/env python3
"""Incident-specific journal validation. Does not open accelerator nodes."""
from dataclasses import dataclass
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

_spec = importlib.util.spec_from_file_location('gate_policy_t026', Path(__file__).with_name('gate_policy_t026.py'))
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

BOOT = re.compile(r'[0-9a-f]{32}')
CURSOR = re.compile(r's=([0-9a-f]{32});i=([0-9a-f]+);b=([0-9a-f]{32});m=([0-9a-f]+);t=([0-9a-f]+);x=([0-9a-f]+)')
FIELDS = {'__CURSOR', '__SEQNUM', '__SEQNUM_ID', '__MONOTONIC_TIMESTAMP', '__REALTIME_TIMESTAMP', '_BOOT_ID', '_TRANSPORT'}
PATHS = {
    '0000:19:00.0': ('0000:00:02.2', '0000:15:00.0', '0000:16:00.0', '0000:17:00.0', '0000:18:00.0', '0000:19:00.0'),
    '0000:49:00.0': ('0000:00:02.2', '0000:15:00.0', '0000:16:01.0', '0000:47:00.0', '0000:48:00.0', '0000:49:00.0'),
}
LANDMARKS = (
    ('start', 'thunderbolt 0-3: new device found, vendor=0xb8 device=0x2463'),
    ('target_tunnel', 'thunderbolt 0-1: new device found, vendor=0xb8 device=0x2463'),
    ('other_first_link_up', 'pcieport 0000:16:01.0: pciehp: Slot(0-1): Link Up'),
    ('target_link_up', 'pcieport 0000:16:00.0: pciehp: Slot(0): Link Up'),
    ('target_enumerated', 'pci 0000:19:00.0: [1e52:b140] type 00 class 0x120000 PCIe Endpoint'),
    ('target_driver_bound', 'tenstorrent 0000:19:00.0: Found a Tenstorrent Blackhole device'),
    ('target_forwarding', 'tenstorrent 0000:19:00.0: FW log forwarding enabled'),
    ('other_link_down', 'pcieport 0000:16:01.0: pciehp: Slot(0-1): Link Down'),
    ('other_link_recovered', 'pcieport 0000:16:01.0: pciehp: Slot(0-1): Link Up'),
    ('other_reenumerated', 'pci 0000:49:00.0: [1e52:b140] type 00 class 0x120000 PCIe Endpoint'),
    ('other_driver_rebound', 'tenstorrent 0000:49:00.0: Found a Tenstorrent Blackhole device'),
    ('end', 'tenstorrent 0000:49:00.0: FW log forwarding enabled'),
)
EXCEPTIONS = (
    'pcieport 0000:16:01.0: pciehp: Slot(0-1): Link Down',
    'pcieport 0000:48:00.0: pciehp: Timeout on hotplug command 0x1038 (issued 1001 msec ago)',
    'pcieport 0000:48:00.0: pciehp: Timeout on hotplug command 0x0000 (issued 1118 msec ago)',
)
LOSS = re.compile(r'\b(?:missed|lost|dropped) [0-9]+ (?:kernel |kmsg |journal )?(?:messages|entries)\b|'
                  r'\b(?:[0-9]+ (?:kernel |kmsg |journal )?(?:messages|entries) (?:lost|dropped|suppressed))\b|'
                  r'\b(?:journal|kmsg|printk)\b.*\b(?:corrupt|truncat|overrun|lost messages)', re.I)
PORT = re.compile(r'(?<![0-9a-f:])(?:0000:)?(?:00:02\.2|15:00\.0|16:00\.0|16:01\.0|17:00\.0|18:00\.0|19:00\.0|47:00\.0|48:00\.0|49:00\.0)\b', re.I)
LATER = re.compile(r'\b(?:USB4|thunderbolt|tenstorrent)\b|\b(?:disconnect(?:ed)?|link down|suspend(?:ing)?|hibernat\w*|'
                   r'low-level resume|system resum(?:e|ption))\b', re.I)


def need(condition, message):
    if not condition:
        raise ValueError(message)


def unique_keys(items):
    result = {}
    for key, value in items:
        need(key not in result, f'duplicate JSON key: {key}')
        result[key] = value
    return result


def decimal(value):
    need(isinstance(value, str) and re.fullmatch(r'(?:0|[1-9][0-9]*)', value), 'invalid decimal journal field')
    return int(value)


@dataclass(frozen=True)
class Row:
    cursor: str
    boot: str
    seqid: str
    seq: int
    mono: int
    realtime: int
    transport: str
    message: str | None

    @property
    def meta(self):
        return [self.cursor, self.boot, self.seqid, self.seq, self.mono, self.realtime, self.transport]

    @property
    def ref(self):
        return {'cursor': self.cursor, 'seq': self.seq, 'monotonic_us': self.mono, 'message': self.message}


def load(path, boot, kernel):
    rows = []
    with path.open(encoding='utf-8', errors='strict') as stream:
        for number, line in enumerate(stream, 1):
            try:
                item = json.loads(line, object_pairs_hook=unique_keys)
                need(isinstance(item, dict) and item.keys() == FIELDS.union({'MESSAGE'} if kernel else ()),
                     'unexpected journal record fields')
                need(all(isinstance(v, str) for v in item.values()), 'ambiguous or nontext journal field')
                cursor = CURSOR.fullmatch(item['__CURSOR'])
                need(cursor is not None, 'unexpected journal cursor format')
                seqid, seq_hex, boot_id, mono_hex, time_hex, _ = cursor.groups()
                seq, mono, rt = (decimal(item[k]) for k in ('__SEQNUM', '__MONOTONIC_TIMESTAMP', '__REALTIME_TIMESTAMP'))
                need(boot_id == item['_BOOT_ID'] == boot and seqid == item['__SEQNUM_ID'] and
                     (seq, mono, rt) == tuple(int(h, 16) for h in (seq_hex, mono_hex, time_hex)),
                     'journal cursor metadata or boot mismatch')
                transport = item['_TRANSPORT']
                need(transport and (not kernel or transport == 'kernel'), 'unexpected journal transport')
                if rows:
                    p = rows[-1]
                    need(seqid == p.seqid and seq > p.seq and mono >= p.mono, 'journal sequence/monotonic ambiguity')
                    need(kernel or seq == p.seq + 1, f'journal sequence gap after {p.seq}')
                rows.append(Row(item['__CURSOR'], boot_id, seqid, seq, mono, rt, transport, item.get('MESSAGE')))
            except (TypeError, ValueError) as err:
                raise ValueError(f'{path}:{number}: {err}') from err
    need(rows, f'no journal records in {path}')
    return rows


def digest(rows, kernel):
    h = hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row.meta + ([row.message] if kernel else []), ensure_ascii=True,
                            separators=(',', ':')).encode('ascii') + b'\n')
    return h.hexdigest()


def crosscheck(kernel, index):
    need(kernel[0].message.startswith('Linux version '), 'missing kernel boot-start record')
    indexed = [r.meta for r in index if r.transport == 'kernel']
    need(indexed == [r.meta for r in kernel], 'kernel messages and all-transport journal index disagree')


def checked_landmarks(case, kernel):
    found = {r.cursor: r for r in kernel}
    need(isinstance(case['landmarks'], dict) and set(case['landmarks']) == {name for name, _ in LANDMARKS},
         'unexpected incident landmark set')
    result = []
    for name, message in LANDMARKS:
        ref = case['landmarks'][name]
        row = found.get(ref['cursor'])
        need(row is not None and row.ref == ref and row.message == message, f'missing or changed incident landmark: {name}')
        need(not result or (row.seq > result[-1].seq and row.mono > result[-1].mono), 'incident landmark order is ambiguous')
        result.append(row)
    return result, found


def validate(case, kernel, index):
    crosscheck(kernel, index)
    landmarks, found = checked_landmarks(case, kernel)
    start, end = landmarks[0], landmarks[-1]
    need(digest((r for r in index if r.seq <= end.seq), False) == case['index_prefix_sha256'],
         'retained boot journal index before recovery changed or has a gap')
    need(digest((r for r in kernel if r.seq <= end.seq), True) == case['kernel_prefix_sha256'],
         'retained kernel journal before recovery changed or has a gap')
    need(len(case['exceptions']) == len(EXCEPTIONS), 'unexpected number of incident exceptions')
    allowed = set()
    for ref, message in zip(case['exceptions'], EXCEPTIONS):
        row = found.get(ref['cursor'])
        need(row is not None and row.ref == ref and row.message == message and start.seq < row.seq < end.seq,
             'a scoped reconnect exception is missing, changed, or outside its anchors')
        need(list(base.journal_issues([message])), 'exception does not correspond to a T026 fault')
        allowed.add(row.cursor)
    need(len(allowed) == len(EXCEPTIONS), 'duplicate reconnect exception')
    need(landmarks[7].cursor in allowed, 'expected other-branch link-down not anchored')
    # Always apply the inherited whole-boot policy. Only the three exact records above are excused.
    issues = []
    for row in kernel:
        lines = row.message.splitlines()
        legacy_fault = bool(list(base.journal_issues(lines)))
        if LOSS.search(row.message):
            issues.append((row, 'journal loss signal'))
        elif legacy_fault and row.cursor not in allowed:
            issues.append((row, 'unapproved whole-boot fault'))
        elif row.seq > end.seq and (PORT.search(row.message) or LATER.search(row.message)):
            issues.append((row, 'new suspend, disconnect, or topology/device event after recovery'))
    return issues


def boot_id():
    raw = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    need(re.fullmatch(r'[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', raw), 'invalid live boot UUID')
    return raw, raw.replace('-', '')


def topology():
    result = {}
    for bdf, chain in PATHS.items():
        path = (Path('/sys/bus/pci/devices') / bdf).resolve(strict=True)
        need(tuple(path.parts[-len(chain):]) == chain, f'shared path or branch changed for {bdf}')
        result[bdf] = str(path)
    return result


def identity(case):
    boot_uuid, boot = boot_id()
    need(boot == case['boot_id'], 'live boot differs from the approved reconnect boot')
    need(topology() == case['topology'], 'live target/shared/other branch path differs from the approved incident')
    snapshot = f"{boot_uuid} {base.resolve(Path('/dev'), Path('/sys'))}"
    need(snapshot == case['target_snapshot'], 'target node or lock identities changed since the approved incident')
    return snapshot


def main(args):
    need(len(args) in (2, 4), 'usage: gate_reconnect_t027.py {identity CASE | check CASE KERNEL INDEX}')
    case = json.loads(Path(args[1]).read_text(), object_pairs_hook=unique_keys)
    need(BOOT.fullmatch(case['boot_id']), 'invalid incident boot ID')
    if args[0] == 'identity' and len(args) == 2:
        print(identity(case))
    elif args[0] == 'check' and len(args) == 4:
        kernel = load(Path(args[2]), case['boot_id'], True)
        index = load(Path(args[3]), case['boot_id'], False)
        issues = validate(case, kernel, index)
        for row, reason in issues:
            print(f'{reason} at monotonic {row.mono}us ({row.cursor}): {row.message}', file=sys.stderr)
        need(not issues, f'{len(issues)} journal blocker(s) outside the exact reconnect exceptions')
        print(f'T027 journal passed: boot={case["boot_id"]} exact_reconnect_exceptions={len(EXCEPTIONS)} end={case["landmarks"]["end"]["cursor"]}')
    else:
        raise ValueError('unknown T027 policy operation')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as err:
        sys.exit(f'T027 refused: {err}')
