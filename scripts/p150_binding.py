"""Resolve physical P150a identities without opening any device. Pin mappings for a session."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat

from install_p150 import need

A = '0000040331924050'
B = '000004033192413D'
SYS = Path('/sys/class/tenstorrent')
DEV = Path('/dev/tenstorrent')
CHAR = Path('/sys/dev/char')


@dataclass(frozen=True)
class Binding:
    serial: str
    card: Path
    node: Path
    pci: Path
    device: int
    inode: int
    sys_inode: int

    def log_line(self, slot):
        return f'BH bound slot={slot} serial={self.serial} node={self.node} pci={self.pci.name}'

    def heartbeat(self):
        return int((self.card / 'tt_heartbeat').read_text())


def resolve(serials):
    need(serials and len(set(serials)) == len(serials) and set(serials) <= {A, B}, 'invalid or duplicate P150a serials')
    found = {}
    for card in SYS.iterdir():
        if not card.name.startswith('tenstorrent!'):
            continue
        serial = (card / 'tt_serial').read_text().strip()
        if serial not in serials:
            continue
        need(serial not in found, 'duplicate P150a serial ' + serial)
        index = card.name.split('!', 1)[1]
        need(re.fullmatch('[0-9]+', index) and (card / 'tt_card_type').read_text().strip() == 'p150a',
             'invalid P150a identity ' + serial)
        node = DEV / index
        st = node.lstat()
        number = f'{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}'
        need(stat.S_ISCHR(st.st_mode) and (card / 'dev').read_text().strip() == number and
             (CHAR / number).samefile(card), 'wrong P150a character device: ' + str(node))
        found[serial] = Binding(serial, card, node, (card / 'device').resolve(strict=True),
                                st.st_rdev, st.st_ino, card.stat().st_ino)
    need(set(found) == set(serials), 'missing P150a serial: ' + ','.join(sorted(set(serials) - set(found))))
    need(len({b.pci for b in found.values()}) == len({b.device for b in found.values()}) == len(found), 'aliased P150a')
    return tuple(found[s] for s in serials)


def verify(bindings):
    need(resolve(tuple(b.serial for b in bindings)) == bindings, 'P150a mapping changed during session')


def check_fds(pid, bindings):
    """Require the requested set, including the pinned inode/rdev, not just matching link text."""
    expected = {str(b.node): b for b in bindings}
    seen = set()
    paths = set()
    for fd in (Path('/proc') / str(pid) / 'fd').iterdir():
        try:
            path = os.readlink(fd)
        except FileNotFoundError:
            continue
        paths.add(path)
        if path.startswith(str(DEV) + '/'):
            need(path in expected, 'unexpected P150a FD: ' + path)
            st = fd.stat()
            b = expected[path]
            need(stat.S_ISCHR(st.st_mode) and (st.st_rdev, st.st_ino) == (b.device, b.inode), 'P150a FD identity mismatch')
            seen.add(path)
    need(seen == set(expected), 'missing P150a FD')
    return paths
