"""Locked, serial-bound active P150a preflight. Never performs PCI recovery."""
import argparse
import contextlib
import fcntl
import os
from pathlib import Path
import re
import signal
import subprocess as sp
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p150_binding as binding
from install_p150 import DEST, HOME, LAB, need, sha, stamp

EXE = DEST/'p150-canary'
PIN = '28670c555ddb4985185b4dd8867c464f5f9cdd24d53efd03a370940ee50640ec'
LOCKS = (DEST.parent/'device.lock', LAB/'.scratch/T368/device.lock')
CARDS = {'A':binding.A, 'B':binding.B}
BDF = re.compile(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]')
STAGES = ['binding','reference','open','firmware','workers','BAR4','pool','DMA','post-workers','answer','park','close']

@contextlib.contextmanager
def exclusive():
    with contextlib.ExitStack() as stack:
        handles = []
        for path in LOCKS:
            stamp(path)
            lock = stack.enter_context(path.open('rb'))
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            need(os.path.samestat(os.fstat(lock.fileno()),path.lstat()),'lock changed')
            handles.append(lock.fileno())
        yield tuple(handles)


def identity(b):
    label = 'A' if b.serial == binding.A else 'B'
    return f'card={label} serial={b.serial} node={b.node} pci={b.pci.name}'


def recovery(b):
    endpoint, bridge = b.pci.name, b.pci.parent.name
    if not (BDF.fullmatch(endpoint) and BDF.fullmatch(bridge)):
        return 'No validated upstream bridge; inspect the current PCI topology manually.'
    root = '/sys/bus/pci/devices'
    return ('Manual recovery only after operator approval, stopping all clients, checking for openers '
            'and revalidating serial and bridge. Never remove a busy device.\n'
            f'echo 1 | sudo tee {root}/{endpoint}/remove\n'
            f'echo 1 | sudo tee {root}/{bridge}/rescan')


def validate(b, rc, text):
    stages = re.findall(r'^stage=(\S+)$',text,re.M)
    failure = next((l for l in text.splitlines() if l.startswith('FAIL ')),None)
    if rc or failure:
        raise RuntimeError(failure or f'child exit {rc} stage={stages[-1] if stages else "exec"}')
    need(stages==STAGES, 'missing or reordered stage')
    need(re.findall(r'^BH bound .*$',text,re.M)==[b.log_line(0)],'binding mismatch')
    for marker in ('GRID id=0 usable=120 selected=120 ', 'DMA id=0 mapped_kib=1024 mode=KMD_NOC_DMA',
                   'ncrisc=120/120 ', 'MOE id=0 dma=1 seq=1 ', 'in_bytes=10240 out_bytes=10240',
                   'MOE id=0 input_matched_prefix=10240/10240', 'BH parked all opened cards'):
        need(text.count(marker)==1,'missing/duplicate '+marker)
    result = re.findall(r'^PASS serial=(\S+) channels=8 words=256 lanes=5120 rel_L2=(\S+)$',text,re.M)
    need(len(result)==1 and result[0][0]==b.serial and 0<=float(result[0][1])<.02,'bad KAT receipt')
    return result[0][1]


def one(b, fds):
    # Native firmware and dispatch have bounded waits. Never SIGKILL a DMA worker on a timer.
    before = stamp(EXE)
    need(sha(EXE)==PIN and stamp(EXE)==before,'canary binary drift')
    child = sp.run([EXE,'--locked',*map(str,fds),b.node,b.pci.name], pass_fds=fds,
                   stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,
                   start_new_session=True,env={'LANG':'C','BASALT_BH_SERIALS':b.serial,'BH_DIAG':'1'})
    need(stamp(EXE)==before,'canary binary changed')
    return validate(b,child.returncode,child.stdout)


def run(svc, cards, fds):
    start = time.monotonic()
    need(tuple(b.serial for b in cards) in ((binding.A,), (binding.B,), (binding.A,binding.B)), 'invalid serial order')
    need(len(fds)==2 and len(set(fds))==2,'missing locks')
    svc.journal()
    need(min(svc.shutil.disk_usage(p).free for p in (HOME,DEST))>=60*svc.GIB,'disk reserve')
    initial = {}
    try:
        for b in cards:
            stage='preflight'
            binding.verify((b,))
            svc.card_health(b,idle=True)
            initial[b.serial]=b.heartbeat()
        for b in cards:
            stage='canary'
            need(not svc.STOP,'stop requested')
            binding.verify((b,))
            rel=one(b,fds)
            stage='postflight'
            binding.verify((b,))
            svc.card_health(b)
            svc.journal()
            print(f'Canary {identity(b)} workers=120 channels=8 DMA=1 lanes=5120 rel_L2={rel}',flush=True)
        # The driver may take a moment to idle after the last close. Share the wait across cards.
        until=time.monotonic()+2.5
        for b in cards:
            stage='idle/heartbeat'
            while time.monotonic()<until and (svc.read(b.card/'tt_aiclk')!='800' or b.heartbeat()==initial[b.serial]):
                time.sleep(.025)
            svc.card_health(b,idle=True)
            need(b.heartbeat()>initial[b.serial],'heartbeat stalled or reset')
        binding.verify(cards)
        svc.journal()
    except (OSError, ValueError, RuntimeError, sp.SubprocessError) as exc:
        raise RuntimeError(f'{identity(b)} stage={stage}: {exc}\n{recovery(b)}') from exc
    elapsed=time.monotonic()-start
    print(f'BH parked all opened cards; canary elapsed={elapsed:.3f}s',flush=True)
    return elapsed


def main():
    import p150_service as svc
    parser=argparse.ArgumentParser(prog='check_p150.sh',description=__doc__,allow_abbrev=False)
    parser.add_argument('--card',choices=['A','B','both'],default='both')
    opts=parser.parse_args()
    need(os.getuid()!=0 and HOME==Path(svc.pwd.getpwuid(os.getuid()).pw_dir),'use deployment account')
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP): signal.signal(sig,svc.request_stop)
    ids=tuple(CARDS.values()) if opts.card=='both' else (CARDS[opts.card],)
    with exclusive() as fds:
        cards=binding.resolve(ids)
        run(svc,cards,fds)
        need(not svc.STOP,'stop requested')

if __name__=='__main__':
    try: main()
    except (OSError,RuntimeError,ValueError,sp.SubprocessError) as exc:
        raise SystemExit(f'check_p150: {exc}') from None
