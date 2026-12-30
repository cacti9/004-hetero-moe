"""Read-only Btrfs scratch inventory. FIEMAP logical lengths are not physical compressed sizes."""
from collections import Counter
import fcntl, os, stat, struct, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / '.scratch'
G = 2**30
HEADER = struct.Struct('=QQIIII')
EXTENT = struct.Struct('=QQQQQIIII')
FIEMAP = 0xc020660b  # FS_IOC_FIEMAP, Linux x86_64
LAST, ENCODED, INLINE, SHARED = 1, 8, 0x200, 0x2000
COUNT = 256


def file_usage(path, st):
    result = Counter(blocks=512*st.st_blocks, files=1)
    if st.st_nlink > 1:  # never credit a hard-linked file as separately disposable
        result['hardlink'] = 512*st.st_blocks
        return result
    if not st.st_size:
        return result
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if os.fstat(fd).st_ino != st.st_ino:
            raise ValueError(path)
        buf = bytearray(HEADER.size + EXTENT.size*COUNT)
        pos = 0
        while True:
            HEADER.pack_into(buf, 0, pos, (1 << 64)-1-pos, 0, 0, COUNT, 0)  # no sync
            fcntl.ioctl(fd, FIEMAP, buf)
            n = HEADER.unpack_from(buf)[3]
            if not n:
                break
            for i in range(n):
                start, _, size, _, _, flags, *_ = EXTENT.unpack_from(buf, HEADER.size+i*EXTENT.size)
                if flags & INLINE:
                    category = 'inline'
                elif flags & SHARED:
                    category = 'shared'
                elif flags & ~(LAST | ENCODED):
                    category = 'other'
                else:
                    category = 'encoded' if flags & ENCODED else 'plain'
                result[category] += size
            if flags & LAST:
                break
            if start+size <= pos:
                raise ValueError(path)
            pos = start+size
        if os.fstat(fd).st_ctime_ns != st.st_ctime_ns:
            raise ValueError(path)
    finally:
        os.close(fd)
    return result


def inventory(folder, device):
    st = folder.lstat()
    if st.st_dev != device or stat.S_ISLNK(st.st_mode):
        return Counter()
    if stat.S_ISREG(st.st_mode):
        return file_usage(folder, st)
    total = Counter()
    if stat.S_ISDIR(st.st_mode):
        for item in folder.iterdir():
            total.update(inventory(item, device))
    return total


def show(name, counts):
    exclusive = counts['plain'] + counts['encoded']
    print(f'{name:28} {counts["files"]:6} {exclusive/G:9.5f}',
          *(f'{counts[k]/G:9.5f}' for k in ('plain','encoded','shared','inline','other','hardlink')))


if __name__ == '__main__':
    dev = ROOT.stat().st_dev
    dirs = {p.name:inventory(p, dev) for p in ROOT.iterdir() if p.name != 'T437'}
    print('Name                          Files Exclusive     Plain   Encoded    Shared    Inline     Other  Hardlink (GiB)')
    for name in sorted(dirs, key=lambda k:dirs[k]['plain']+dirs[k]['encoded'], reverse=True):
        show(name, dirs[name])
    for name in ['T429/excluded-15992','T429/rows','T373/mini']:
        show(name, inventory(ROOT/name, dev))
    show('total (excl. T437)', sum(dirs.values(), Counter()))
    print('free GiB home, ResourceVol', *(shutil.disk_usage(p).free/G for p in [Path.home(),ROOT]))
