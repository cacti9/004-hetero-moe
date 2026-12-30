"""Private N2 startup guard. No CLI to acquire locks, bypass the KAT, or recover devices."""
import fcntl
import os
from pathlib import Path
import signal
import stat
import sys

LAB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(LAB/'scripts'))
import p150_service as guard
import p150_canary as canary
import p150_binding as binding
from install_p150 import need


def inherited(fds, paths):
    need(len(fds) == len(paths) == len(set(fds)) == 2, 'lock count')
    for fd, path in zip(fds, paths, strict=True):
        s = os.fstat(fd)
        need(fd > 2 and stat.S_ISREG(s.st_mode) and os.path.samestat(s, path.lstat()), 'lock identity')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def main(argv):
    need(os.getuid() != 0 and len(argv) == 3 and argv[0] == '--locked', 'not a standalone launcher')
    fds = tuple(map(int, argv[1:]))
    inherited(fds, canary.LOCKS)
    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, guard.request_stop)
    cards = binding.resolve((binding.A, binding.B))
    canary.run(guard, cards, fds)
    need(not guard.STOP, 'preflight interrupted')
    binding.verify(cards)
    inherited(fds, canary.LOCKS)


if __name__ == '__main__':
    main(sys.argv[1:])
