"""Strict, independent CPU reader for private GSQ348v1 files."""

from array import array
from collections import namedtuple
import math
import os
from pathlib import Path
import stat
import struct
import sys
import zlib

Row = namedtuple('Row', 'position ids weights x')
_HEADER = struct.Struct('<8s4I')
_PREFIX = struct.Struct('<I6i6f')
_RECORD_SIZE = 20532
_COUNT = 128
_SIZE = _HEADER.size + _COUNT * _RECORD_SIZE + 8


def _open_private(path):
    # Walk from the root with directory descriptors; neither intermediate nor
    # final path components may be followed through a symlink.
    if not isinstance(path, Path) or not path.is_absolute() or path.name != 'gsq.bin':
        raise ValueError('invalid GSQ file')
    text = str(path)
    if os.path.normpath(text) != text or os.path.realpath(text) != text:
        raise ValueError('invalid GSQ file')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    directory = os.open('/', flags)
    try:
        for component in path.parts[1:-1]:
            new = os.open(component, flags, dir_fd=directory)
            os.close(directory)
            directory = new
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError('invalid GSQ file')
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1
                    or info.st_size != _SIZE):
                raise ValueError('invalid GSQ file')
            with os.fdopen(fd, 'rb') as stream:
                fd = -1
                data = stream.read(_SIZE + 1)
                after = os.fstat(stream.fileno())
            if len(data) != _SIZE or (info.st_size, info.st_mtime_ns, info.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError('invalid GSQ file')
            return data
        finally:
            if fd != -1:
                os.close(fd)
    finally:
        os.close(directory)


def load(path: Path, case: int):
    """Read and validate all records before returning immutable row metadata.

    Raises ValueError for any invalid input, without revealing file contents.
    """
    if type(case) is not int or not 0 <= case <= 7:
        raise ValueError('invalid GSQ file')
    try:
        data = _open_private(path)
        magic, file_case, count, record_size, checksum = _HEADER.unpack_from(data)
        records = memoryview(data)[_HEADER.size:-8]
        if (magic != b'GSQ348v1' or file_case != case or count != _COUNT
                or record_size != _RECORD_SIZE or data[-8:] != b'END348\r\n'
                or zlib.adler32(records) != checksum):
            raise ValueError('invalid GSQ file')
        rows = []
        for position in range(_COUNT):
            offset = position * _RECORD_SIZE
            values = _PREFIX.unpack_from(records, offset)
            ids, weights = values[1:7], values[7:13]
            if (values[0] != position or len(set(ids)) != 6
                    or any(i < 0 or i >= 384 for i in ids)
                    or any(not math.isfinite(w) or w <= 0 for w in weights)
                    or abs(sum(weights) - 1.5) > 1e-5):
                raise ValueError('invalid GSQ file')
            raw_x = records[offset + _PREFIX.size:offset + _RECORD_SIZE]
            if sys.byteorder == 'little':
                x = raw_x.cast('f')
            else:
                floats = array('f')
                floats.frombytes(raw_x)
                floats.byteswap()
                x = memoryview(floats.tobytes()).cast('f')
            if any(not math.isfinite(v) for v in x) or not any(x):
                raise ValueError('invalid GSQ file')
            rows.append(Row(position, ids, weights, x))
        return tuple(rows)
    except (OSError, ValueError, struct.error, OverflowError):
        raise ValueError('invalid GSQ file') from None
