"""Linux-only, local child-process demonstrations; not a production collector."""
import os
import selectors
import subprocess
import sys
import time


CHILD = r'''
import os, sys, time
mode, path = sys.argv[1:]
if mode == 'race':
    os.write(1, b'R')
    os.read(0, 1)
    sys.exit(0)
sizes = {'good': 8, 'short': 7, 'large': 9, 'bad_rc': 8,
         'eof_alive': 8, 'timeout': 8}
with open(path, 'wb', buffering=0) as f:
    f.write(b'x' * sizes[mode])
if mode == 'eof_alive':
    os.close(1)
    time.sleep(30)
if mode == 'timeout':
    time.sleep(30)
sys.exit(3 if mode == 'bad_rc' else 0)
'''


def spawn(mode, path=''):
    return subprocess.Popen([sys.executable, '-c', CHILD, mode, path],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)


def cleanup(child):
    if child.poll() is None:
        child.kill()
    child.wait()
    child.stdin.close()
    child.stdout.close()


def race():
    """Return pre-release poll and post-exit readlink result, before reaping."""
    child = spawn('race')
    try:
        # select bounds even a broken child handshake.
        with selectors.DefaultSelector() as sel:
            sel.register(child.stdout, selectors.EVENT_READ)
            if not sel.select(2) or os.read(child.stdout.fileno(), 1) != b'R':
                raise RuntimeError('child did not become ready')
            before = child.poll()
            child.stdin.write(b'X')
            child.stdin.flush()
            if not sel.select(2) or os.read(child.stdout.fileno(), 1) != b'':
                raise RuntimeError('child did not close stdout')
        # A zombie may persist, but Linux removes its exe link on exit.
        try:
            os.readlink(f'/proc/{child.pid}/exe')
        except FileNotFoundError:
            missing = True
        else:
            missing = False
        return before, missing
    finally:
        cleanup(child)


def terminal(child, inode_fd, expected_size, timeout):
    """Accept only exact open-inode size, rc 0, and stdout EOF by deadline.

    Deliberately narrow: caller owns this child and already-open output inode;
    no content, pathname identity, durability, or inference checks are implied.
    """
    deadline = time.monotonic() + timeout
    eof = False
    with selectors.DefaultSelector() as sel:
        sel.register(child.stdout, selectors.EVENT_READ)
        while True:
            rc = child.poll()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            if eof and rc is not None:
                return rc == 0 and os.fstat(inode_fd).st_size == expected_size
            if eof:
                # No readable descriptors remain; poll for child exit until deadline.
                time.sleep(min(0.01, remaining))
            else:
                for key, _ in sel.select(min(0.01, remaining)):
                    if not os.read(key.fd, 4096):
                        eof = True
                        sel.unregister(key.fileobj)
