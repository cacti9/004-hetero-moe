"""Wait for T042's downloader without taking the control service's lock."""
import os
from pathlib import Path
import select
import sys

base = Path(__file__).resolve().parents[1] / '.scratch/T042'
pack = base / 'DeepSeek-V4.1-Flash-1214-STQ-1.750bpw-v2.basalt'
expected = 'SHA256 PASS 62ba6501ffaea903b00b5cd0ff85d67a793856a969cc2423c51b8d9518f57e75'
pid = int(sys.argv[1])
try:
    fd = os.pidfd_open(pid)
except ProcessLookupError:
    fd = None
if fd is not None:
    try:
        try:
            args = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
        except FileNotFoundError:
            args = []
        if any(args):
            if not any(arg.endswith(b'scripts/fetch_basalt_control.py') for arg in args):
                raise SystemExit('Unexpected PID owner; refusing to wait')
            events = select.poll()
            events.register(fd, select.POLLIN)
            if not events.poll(7200_000):
                raise SystemExit('Two-hour wait expired; downloader left untouched')
    finally:
        os.close(fd)
lines = (base/'download.log').read_text().splitlines()
print('\n'.join(lines[-4:]))
if not (lines and lines[-1].startswith(expected+' ') and pack.is_file() and pack.stat().st_size == 300093740257):
    raise SystemExit('Downloader exited without a verified pack')
print('Verified T042 pack published. Check the existing control service.')
