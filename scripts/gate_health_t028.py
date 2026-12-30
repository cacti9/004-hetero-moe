#!/usr/bin/env python3
"""Read-only current-health gate for the recovered P150a and shared USB4 path."""
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import time

_spec = importlib.util.spec_from_file_location('gate_reconnect_t027', Path(__file__).with_name('gate_reconnect_t027.py'))
evidence = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = evidence
_spec.loader.exec_module(evidence)

US = 1_000_000
QUIET_US = 900 * US
FRESH_US = 60 * US
# Negotiated values from both read-only post-reconnect measurements; not PCIe capability maxima.
PROFILE = {
    '0000:00:02.2': ('16.0', 2), '0000:15:00.0': ('16.0', 2),
    '0000:16:00.0': ('2.5', 1), '0000:17:00.0': ('2.5', 1),
    '0000:18:00.0': ('16.0', 4), '0000:19:00.0': ('16.0', 4),
    '0000:16:01.0': ('2.5', 1), '0000:47:00.0': ('2.5', 1),
    '0000:48:00.0': ('16.0', 4), '0000:49:00.0': ('16.0', 4),
}
AER_DEVICE = {'aer_dev_correctable': 'TOTAL_ERR_COR', 'aer_dev_nonfatal': 'TOTAL_ERR_NONFATAL',
              'aer_dev_fatal': 'TOTAL_ERR_FATAL'}
AER_AGGREGATE = ('aer_rootport_total_err_cor', 'aer_rootport_total_err_nonfatal', 'aer_rootport_total_err_fatal')
TARGET_PORTS = {'0000:16:00.0', '0000:17:00.0', '0000:18:00.0'}
OTHER_PORTS = {'0000:16:01.0', '0000:47:00.0', '0000:48:00.0'}
# Classify recoverable transport-control history by type, branch, and subsequent recovery,
# never by an exact historical fault record, timestamp, or blanket time cutoff.
HOTPLUG = re.compile(
    r'pcieport (0000:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]): (?:'
    r'pciehp: (?:Slot\([0-9-]+\): Link Down|Timeout on hotplug command 0x[0-9a-f]+ \(issued [0-9]+ msec ago\)|'
    r'pcie_poll_cmd: no response from device)|Unable to change power state from D0 to D3hot, device inaccessible)')
SEVERE = re.compile(
    r'\bAER:.*\b(?:error|fatal|uncorrect|corrupt)|PCIe Bus Error|\bDPC:.*containment|'
    r'\b(?:IOMMU|DMAR|AMD-Vi)\b.*\b(?:faults?|errors?)\b|\bIO_PAGE_FAULT\b|'
    r'\b(?:machine check exception|hardware error|uncorrectable error|uncorrected error|fatal error|'
    r'completion timeout|surprise down|kernel panic)\b', re.I)
TARGET_EVENT = re.compile(r'\b(?:0000:)?(?:00:02\.2|15:00\.0|16:00\.0|17:00\.0|18:00\.0|19:00\.0)\b|\bthunderbolt 0-1:', re.I)


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def json_text(value):
    return json.dumps(value, sort_keys=True, indent=2) + '\n'


def read_json(path):
    return json.loads(path.read_text(), object_pairs_hook=evidence.unique_keys)


def measure_clock():
    return time.monotonic_ns() // 1000


def recovery(case, kernel, index):
    evidence.crosscheck(kernel, index)
    ordered, _ = evidence.checked_landmarks(case, kernel)
    refs = {name: row for (name, _), row in zip(evidence.LANDMARKS, ordered)}
    target, end = refs['target_forwarding'], refs['end']
    need(evidence.digest((r for r in kernel if r.seq <= end.seq), True) == case['kernel_prefix_sha256'],
         'sealed kernel history or recovery changed')
    need(evidence.digest((r for r in index if r.seq <= end.seq), False) == case['index_prefix_sha256'],
         'sealed journal index or recovery changed')
    return target, end


def classify(kernel, target, end):
    history, blockers = [], []
    for row in kernel:
        message = row.message
        legacy_fault = bool(list(evidence.base.journal_issues(message.splitlines())))
        if evidence.LOSS.search(message):
            blockers.append(('journal loss', row))
        elif SEVERE.search(message):
            blockers.append(('severe fault requires independent resolution, even before recovery', row))
        elif row.seq > end.seq and (legacy_fault or evidence.PORT.search(message) or evidence.LATER.search(message)):
            blockers.append(('new fault, topology, or power event after shared-path recovery', row))
        elif row.seq > target.seq and TARGET_EVENT.search(message):
            blockers.append(('target or common upstream event after target recovery', row))
        elif legacy_fault:
            event = HOTPLUG.fullmatch(message)
            port = event[1] if event else None
            if (port in TARGET_PORTS and row.seq < target.seq) or (port in OTHER_PORTS and row.seq < end.seq):
                history.append(('historical transport-control event followed by verified branch recovery', row))
            else:
                blockers.append(('historical fault without verified branch recovery or classification', row))
        elif row.seq <= end.seq and (evidence.PORT.search(message) or evidence.LATER.search(message)):
            history.append(('historical topology/power diagnostic', row))
    return history, blockers


def check_coverage(kernel, index, end, now, min_coverage=0):
    need(now >= index[-1].mono >= kernel[-1].mono, 'future or inconsistent journal monotonic time')
    need(now - kernel[-1].mono <= FRESH_US and now - index[-1].mono <= FRESH_US, 'journal coverage is stale')
    need(kernel[-1].mono - end.mono >= QUIET_US, 'fewer than 900 seconds of recorded shared-path quiet time')
    need(index[-1].mono >= min_coverage, 'journal index does not cover the workload exit marker')


def aer_count(path, total, required):
    try:
        lines = path.read_text(encoding='ascii').splitlines()
    except FileNotFoundError:
        need(not required, f'required AER counter unavailable: {path}')
        return None
    if total is None:
        need(len(lines) == 1, f'ambiguous AER aggregate: {path}')
        return evidence.decimal(lines[0])
    pairs = {}
    for line in lines:
        match = re.fullmatch(r'(\w+)\s+([0-9]+)', line)
        need(match is not None and match[1] not in pairs, f'invalid or ambiguous AER file: {path}')
        pairs[match[1]] = evidence.decimal(match[2])
    got = {name for name in pairs if name.startswith('TOTAL_ERR_')}
    need(got == {total}, f'missing or wrong AER total: {path}')
    need(not any(value for name, value in pairs.items() if name != total) or pairs[total] > 0,
         f'AER detail inconsistent with zero total: {path}')
    return pairs[total]


def link_metadata(sysroot):
    links = {}
    for bdf, (expected_speed, expected_width) in PROFILE.items():
        root = sysroot / 'bus/pci/devices' / bdf
        fields = {}
        for key in ('current_link_speed', 'current_link_width', 'max_link_speed', 'max_link_width',
                    'power_state', 'power/runtime_status'):
            fields[key] = (root / key).read_text(encoding='ascii').strip()
        need(fields['current_link_speed'] == f'{expected_speed} GT/s PCIe' and
             evidence.decimal(fields['current_link_width']) == expected_width,
             f'{bdf} current link differs from verified {expected_speed} GT/s x{expected_width} profile')
        max_speed = re.fullmatch(r'([0-9]+\.[0-9]+) GT/s PCIe', fields['max_link_speed'])
        need(max_speed is not None and float(max_speed[1]) >= float(expected_speed) and
             evidence.decimal(fields['max_link_width']) >= expected_width, f'{bdf} invalid link capabilities')
        need(fields['power_state'] == 'D0' and fields['power/runtime_status'] == 'active', f'{bdf} link is not D0/active')
        counters = {key: aer_count(root / key, total, bdf != '0000:00:02.2') for key, total in AER_DEVICE.items()}
        counters.update({key: aer_count(root / key, None, False) for key in AER_AGGREGATE})
        fields['aer'] = counters
        links[bdf] = fields
    return links


def metadata_blockers(links):
    return [f'{bdf} {key}={count}' for bdf, fields in links.items()
            for key, count in fields['aer'].items() if count not in (0, None)]


def observe(case):
    boot_uuid, boot = evidence.boot_id()
    need(boot == case['boot_id'], 'live boot is not the verified recovery boot')
    topology = evidence.topology()
    need(topology == case['topology'], 'canonical PCI topology differs from verified recovery')
    # Use the independent T026 stable by-id, BDF, sysfs major/minor and shared-lock metadata resolver.
    target = f"{boot_uuid} {evidence.base.resolve(Path('/dev'), Path('/sys'))}"
    need(target == case['target_snapshot'], 'stable target or lock identity changed after verified recovery')
    return {'boot_id': boot, 'target_snapshot': target, 'topology': topology, 'links': link_metadata(Path('/sys'))}


def capture_journal(destination, kernel):
    args = ['journalctl', '-b', '--all', '--no-pager', '-o', 'json']
    if kernel:
        args += ['-k', '--output-fields=MESSAGE,_TRANSPORT,_BOOT_ID']
    else:
        args += ['--output-fields=_TRANSPORT,_BOOT_ID']
    with destination.open('x') as output, destination.with_suffix('.stderr').open('x') as stderr:
        subprocess.run(args, stdout=output, stderr=stderr, check=True, timeout=30)
    need(destination.with_suffix('.stderr').stat().st_size == 0, 'journal diagnostics on stderr')


def check_extension(previous, kernel, index, case, before):
    pre_kernel = evidence.load(previous / 'kernel.jsonl', case['boot_id'], True)
    pre_index = evidence.load(previous / 'journal-index.jsonl', case['boot_id'], False)
    evidence.crosscheck(pre_kernel, pre_index)
    need(kernel[:len(pre_kernel)] == pre_kernel and index[:len(pre_index)] == pre_index,
         'current journal is not an append-only extension of preflight')
    need(read_json(previous / 'sysfs-after.json') == before, 'preflight identity, link or AER evidence changed')


def sample(case, out, previous=None, minimum=0):
    out.mkdir(mode=0o700)
    before = observe(case)
    (out / 'sysfs-before.json').write_text(json_text(before))
    capture_journal(out / 'kernel.jsonl', True)
    capture_journal(out / 'journal-index.jsonl', False)
    after = observe(case)
    (out / 'sysfs-after.json').write_text(json_text(after))
    boot = before['boot_id']
    kernel = evidence.load(out / 'kernel.jsonl', boot, True)
    index = evidence.load(out / 'journal-index.jsonl', boot, False)
    target, end = recovery(case, kernel, index)
    # Keep classified history even when freshness, continuity with preflight, or health fails.
    history, blockers = classify(kernel, target, end)
    for name, records in (('history.jsonl', history), ('blockers.jsonl', blockers)):
        with (out / name).open('x') as output:
            for reason, row in records:
                output.write(json.dumps({'reason': reason, **row.ref}) + '\n')
    unavailable = [f'{bdf}/{key}' for bdf, fields in after['links'].items()
                   for key, count in fields['aer'].items() if count is None]
    clock = measure_clock()
    summary = {'boot_id': boot, 'recorded_quiet_us': kernel[-1].mono - end.mono, 'checked_monotonic_us': clock,
               'kernel_tail_age_us': clock - kernel[-1].mono, 'index_tail_age_us': clock - index[-1].mono,
               'exit_marker_us': minimum, 'history_diagnostics': len(history), 'journal_blockers': len(blockers),
               'nonzero_aer': metadata_blockers(before['links']) + metadata_blockers(after['links']),
               'aer_unavailable': unavailable}
    (out / 'summary.json').write_text(json_text(summary))
    check_coverage(kernel, index, end, clock, minimum)
    need(not blockers, f'{len(blockers)} unresolved historical or current journal blocker(s)')
    need(before == after, 'identity, link, power, or AER changed during the health sample')
    need(not summary['nonzero_aer'], f"nonzero AER: {summary['nonzero_aer']}")
    if previous is not None:
        check_extension(previous, kernel, index, case, before)
    print(f"T028 current health passed: recorded quiet {summary['recorded_quiet_us'] / US:.3f}s; "
          f'{len(history)} historical diagnostics; {len(unavailable)} unavailable optional AER counters')


def main(args):
    if args == ['clock']:
        print(measure_clock())
        return
    need(len(args) in (2, 3, 5), 'usage: gate_health_t028.py {clock | identity CASE | sample CASE OUT [PREFLIGHT EXIT_US]}')
    case = read_json(Path(args[1]))
    need(evidence.BOOT.fullmatch(case['boot_id']) and 'exceptions' not in case, 'invalid health recovery case')
    if args[0] == 'identity' and len(args) == 2:
        print(evidence.identity(case))
    elif args[0] == 'sample' and len(args) in (3, 5):
        sample(case, Path(args[2]), Path(args[3]) if len(args) == 5 else None,
               evidence.decimal(args[4]) if len(args) == 5 else 0)
    else:
        raise ValueError('invalid health operation')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError) as err:
        sys.exit(f'T028 refused: {err}')
