#!/usr/bin/env python3
"""T026 fixed target metadata and kernel-journal policy. Never opens a device node."""
import os
import re
import stat
import sys
from pathlib import Path

BDF = '0000:19:00.0'
ASIC = '8FB73AF33254E512'
KINDS = ('ARC_MSG', 'CHIP_IN_USE', 'MEM_BARRIER', 'PCIE_DMA')
# Pinned UMD pthread_mutex_wrapper on the frozen x86-64 glibc host: 40 + 8 + 4 + 4.
LOCK_SIZE = 56
INDEX = re.compile(r'(?:0|[1-9][0-9]{0,8})')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def lock_names(index):
    require(INDEX.fullmatch(index), f'invalid PCIe index {index!r}')
    return tuple(f'TT_UMD_LOCK.{kind}_{index}_PCIe' for kind in KINDS)


def check_node(node, sys, index):
    """Bind check shared by the host resolver and the in-namespace validator."""
    require(INDEX.fullmatch(index) and node.name == index, 'noncanonical device index')
    info = node.lstat()
    require(stat.S_ISCHR(info.st_mode), f'not a direct character device: {node}')
    major, minor = os.major(info.st_rdev), os.minor(info.st_rdev)
    cls = sys / 'class/tenstorrent' / f'tenstorrent!{index}'
    pci = sys / 'bus/pci/devices' / BDF
    pci_path = pci.resolve(strict=True)
    require(pci_path.name == BDF and (cls / 'device').resolve(strict=True) == pci_path,
            f'{node} does not map to reserved BDF {BDF}')
    cls_path = cls.resolve(strict=True)
    require(cls_path == pci_path / 'tenstorrent' / cls.name,
            f'unexpected sysfs class path {cls_path}')
    # Exactly one kernel registration at the reserved BDF.
    require(tuple(cls_path.parent.iterdir()) == (cls_path,), f'ambiguous class entries for {BDF}')
    require((cls / 'dev').read_text().strip() == f'{major}:{minor}', f'{node} major/minor mismatch')
    char = sys / 'dev/char' / f'{major}:{minor}'
    require(char.resolve(strict=True) == cls_path, f'{node} sysfs char reverse mapping mismatch')
    return f'{info.st_dev}:{info.st_ino}:{major}:{minor}'


def resolve(dev, sys):
    namespace = dev / 'tenstorrent'
    links = namespace / 'by-id'
    shm = dev / 'shm'
    for directory in (namespace, links, shm):
        require(directory.is_dir() and directory.resolve(strict=True) == directory,
                f'noncanonical directory {directory}')
    link = links / f'blackhole-{ASIC}'
    require(link.is_symlink(), f'absent or non-symlink ASIC by-id entry {link}')
    node = link.resolve(strict=True)
    index = node.name
    require(node.parent == namespace and INDEX.fullmatch(index), f'noncanonical ASIC target {node}')
    # Allow exactly one conventional symlink hop, never an intermediary alias.
    require(os.readlink(link) in (f'../{index}', str(node)), f'indirect ASIC target {link}')
    for other in links.iterdir():
        if other != link and re.fullmatch(r'blackhole-[0-9a-fA-F]{16}', other.name):
            require(other.is_symlink() and other.resolve(strict=True) != node,
                    f'conflicting Blackhole by-id entry {other}')
    identity = check_node(node, sys, index)
    locks = []
    for name in lock_names(index):
        lock = shm / name
        info = lock.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == LOCK_SIZE
                and os.access(lock, os.R_OK | os.W_OK), f'not an existing usable host UMD lock: {lock}')
        locks.append(f'{info.st_dev}:{info.st_ino}')
    require(len(set(locks)) == len(KINDS), 'UMD lock inodes are not distinct')
    return ' '.join((index, identity, *locks))


BOOT_TT = re.compile(
    r'tenstorrent (?:[0-9a-f]{4}:)?[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]: (?:'
    r'Found a Tenstorrent Blackhole device|enabling device \([0-9a-f]{4} -> [0-9a-f]{4}\)|'
    r'Clearing untrusted flag \(external-facing port, IOMMU active\)|FW log forwarding enabled)')
BOOT_PCI = re.compile(
    r'pci (?:0000:)?19:00\.0: (?:\[1e52:b140\] type 00 class 0x120000 PCIe Endpoint|'
    r'BAR [024] \[mem 0x[0-9a-f]+-0x[0-9a-f]+ 64bit pref\](?:: assigned)?|'
    r'supports D1 D2|PME# supported from D0 D1(?: D2)? D3hot|Adding to iommu group [0-9]+|'
    r'[\d.]+ Gb/s available PCIe bandwidth, limited by [\d.]+ GT/s PCIe x[0-9]+ link at '
    r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7] \(capable of [\d.]+ Gb/s with [\d.]+ GT/s PCIe x[0-9]+ link\))')
FAULT = re.compile(
    r'\bAER:|PCIe Bus Error|\bDPC:.*containment|\b(?:IOMMU|DMAR|AMD-Vi)\b.*\b(?:faults?|errors?)\b|'
    r'\b(?:IO_PAGE_FAULT|DMA[-_ ]READ.*\bfault|DMA[-_ ]WRITE.*\bfault)\b|'
    r'\b(?:pcie?port|pci)\b.*(?:link down|completion timeout|surprise down|uncorrect(?:ed|able)|'
    r'timeout on hotplug command|no response from device|device inaccessible)', re.I)
RELATED = re.compile(r'(?<![0-9a-f])19:00\.0\b|tenstorrent', re.I)
MODULE_INVENTORY = re.compile(r'Modules linked in:(?: [a-zA-Z0-9_]+(?:\([A-Z]+\))?)+')


def journal_issues(lines):
    for number, line in enumerate(lines, 1):
        text = line.rstrip('\n')
        if FAULT.search(text):
            yield number, text
        elif RELATED.search(text) and not (
            BOOT_TT.fullmatch(text) or BOOT_PCI.fullmatch(text) or MODULE_INVENTORY.fullmatch(text)
            or re.fullmatch(r'tenstorrent: Loading Tenstorrent AI driver module v[0-9]+\.[0-9]+\.[0-9]+', text)
            or text == 'workqueue: work func fw_log_work_handler [tenstorrent] enqueued on deprecated workqueue. Use system_{percpu|dfl}_wq instead.'
        ):
            yield number, text


def check_opening(lines, index):
    require(INDEX.fullmatch(index), 'invalid expected physical PCIe index')
    prefix = 'Opening local chip ids/'
    expected = f'{prefix}PCIe ids: {{0}}/[{index}] and remote chip ids {{}}'
    openings = [line[line.index(prefix):] for line in lines if prefix in line]
    require(openings and all(re.fullmatch(re.escape(expected) + r'(?: \(cluster\.cpp:[0-9]+\))?', line)
                             for line in openings), 'unexpected UMD logical/physical chip mapping')


def main(argv):
    if argv == ['resolve']:
        print(resolve(Path('/dev'), Path('/sys')))
    elif len(argv) == 3 and argv[0] == 'bound-node':
        index, expected = argv[1:]
        require(INDEX.fullmatch(index), 'invalid bound index')
        require(check_node(Path('/dev/tenstorrent') / index, Path('/sys'), index) == expected,
                'bound node identity differs from host snapshot')
    elif len(argv) == 3 and argv[0] == 'opening':
        check_opening(Path(argv[1]).read_text().splitlines(), argv[2])
    elif len(argv) == 2 and argv[0] == 'journal':
        with Path(argv[1]).open(encoding='utf-8', errors='strict') as stream:
            entries = list(stream)
        require(any(line.strip() and line.strip() != '-- No entries --' for line in entries),
                'kernel message snapshot is empty')
        issues = list(journal_issues(entries))
        for number, text in issues:
            print(f'kernel journal line {number}: {text}', file=sys.stderr)
        require(not issues, 'kernel journal contains a fault or unclassified Tenstorrent/target message')
    else:
        raise ValueError('usage: gate_policy_t026.py {resolve | bound-node INDEX IDENTITY | opening FILE INDEX | journal FILE}')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(f'T026 policy refused: {exc}')
