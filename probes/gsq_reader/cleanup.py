"""Private postflight cleanup; caller must first prove complete teardown.

This module does not determine cohort status or stop processes. Call only for a
failed or expired cohort, with exclusive control of the run tree.
"""
import os
import re
import stat
from pathlib import Path


class CleanupError(RuntimeError):
    """The run tree did not satisfy the cleanup safety contract."""


_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_CHILD = re.compile(r'[0-7][SOCR]\Z')
_TARGETS = ('gsq.bin', 'raw', 'stdout')


def _directory(fd):
    s = os.fstat(fd)
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode) != 0o700:
        raise CleanupError('directory owner or mode')
    return s


def _entry(fd, name):
    s = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if s.st_uid != os.getuid() or stat.S_ISLNK(s.st_mode):
        raise CleanupError('unexpected owner or symlink')
    if stat.S_ISREG(s.st_mode):
        if s.st_nlink != 1:
            raise CleanupError('unexpected hard link')
    elif not stat.S_ISDIR(s.st_mode):
        raise CleanupError('unexpected file type')
    return s


def clean(run: Path) -> None:
    """Remove sensitive artifacts from a quiescent failed/expired run.

    Reject noncanonical paths and unsafe entries. Never follows symlinks. Missing
    target files are permitted, supporting interrupted cleanup and partial runs.
    """
    if not isinstance(run, Path) or not run.is_absolute():
        raise CleanupError('run must be an absolute Path')
    path = os.fspath(run)
    if os.path.normpath(path) != path or run.name != 'serial' or run.parent.name != 'T354':
        raise CleanupError('unexpected run path')
    fds = []
    try:
        fd = os.open('/', _FLAGS)
        fds.append(fd)
        for part in run.parts[1:]:
            fd = os.open(part, _FLAGS, dir_fd=fd)
            fds.append(fd)
        parent, root = fds[-2:]
        _directory(parent)
        _directory(root)
        children = []
        # Validate the whole tree before any deletion, not just the targets.
        for name in os.listdir(root):
            s = _entry(root, name)
            if stat.S_ISDIR(s.st_mode):
                if not _CHILD.fullmatch(name):
                    raise CleanupError('unexpected child directory')
                child = os.open(name, _FLAGS, dir_fd=root)
                fds.append(child)
                opened = _directory(child)
                if (s.st_dev, s.st_ino) != (opened.st_dev, opened.st_ino):
                    raise CleanupError('child changed')
                entries = {}
                for item in os.listdir(child):
                    entry = _entry(child, item)
                    if stat.S_ISDIR(entry.st_mode):
                        # env_for sets CUDA_CACHE_PATH to this exact private sibling.
                        # Never traverse or remove its contents.
                        if item=='cuda' and stat.S_IMODE(entry.st_mode)==0o700:
                            continue
                        raise CleanupError('nested directory')
                    entries[item] = entry
                children.append((child, entries))
        for child, entries in children:
            for name in _TARGETS:
                if name in entries:
                    current = _entry(child, name)
                    initial = entries[name]
                    if (current.st_dev, current.st_ino) != (initial.st_dev, initial.st_ino):
                        raise CleanupError('target changed')
                    os.unlink(name, dir_fd=child)
            os.fsync(child)
            for name in _TARGETS:
                try:
                    os.stat(name, dir_fd=child, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise CleanupError('target still present')
        os.fsync(root)
    except OSError as exc:
        raise CleanupError('cleanup filesystem error') from exc
    finally:
        for fd in reversed(fds):
            os.close(fd)
