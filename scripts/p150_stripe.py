"""Fail-closed checks for the Phase 22 STQ dual overlay. No scratch dependencies."""
import json
import os
import stat
import subprocess as sp
from pathlib import Path
from install_p150 import DEST, need, sha, stamp
import p150_stq as stq

RUNTIME = 'phase22/' + stq.DUAL
PIN = '3fe38edcb40e4d94efe1e017cb99a11cb0f9931b00973f62e8c804123b262e76'
DATA = Path.home() / 'p150-stq225-stripe/odd-experts.bin'
SEAL = DEST / 'phase22/stripe.json'
SEAL_SHA = 'db3d0e02cc32a0db134bcee41ea62769a858e643c97d04f9e2cae43904d20108'
ACTIVE = DEST / 'phase22/qualified.json'
AUDIT = '5d9299212593430957ceb414a15f43996e416610cae2cffb9aa16510d3cc303a'
LONG = '059e4f36cc336e6b30cbc1f8340d4f6448fbb3117b45765e9672bbe4ad1d9706'
BASELINE = '85c5d2b700c9ad8a3eeb4901ecd78d9999a7461e7b2b78a5e31388f85703f3c8'
APPROVAL = '86517e4b-a670-480b-8285-73dc7e622431'


def commit():
    return dict(elf=PIN, base=stq.PINS[stq.DUAL], stripe=SEAL_SHA,
                audit=AUDIT, long=LONG, baseline_t437=BASELINE, approval=APPROVAL)


def watch(watched, uuid):
    for p in SEAL, ACTIVE, DATA:
        watched[p] = stamp(p)
    need(sha(SEAL) == SEAL_SHA and json.loads(ACTIVE.read_bytes()) == commit(), 'STQ stripe release drift')
    r = json.loads(SEAL.read_bytes())
    need(r['path'] == str(DATA) and r['stamp'][1:] == watched[DATA][1:] and
         r['source'][1:] == watched[stq.PACK][1:] and r['source_sha'] == stq.DIGEST and
         r['sha256'] == r['readback'] and r['odd'] == 7680, 'STQ stripe identity')
    root = DATA.parent.lstat()
    need(root.st_uid == os.getuid() and stat.S_IMODE(root.st_mode) == 0o700 and
         stat.S_IMODE(DATA.stat().st_mode) == 0o400, 'STQ stripe permissions')
    actual = sp.check_output(['findmnt','-nro','UUID','-T',str(DATA)], text=True, timeout=5).strip()
    need(actual == uuid == r['uuid'] and watched[DATA][0] != watched[stq.PACK][0], 'STQ stripe filesystem')


def storage_health(check_aer):
    for bdf in ('0000:02:00.0', '0000:0b:00.0'):
        dev = Path('/sys/bus/pci/devices') / bdf
        check_aer(dev)
        temps = [int(p.read_text()) for p in dev.glob('nvme/nvme*/hwmon*/temp*_input')]
        need(temps and 0 < min(temps) and max(temps) < 80000, 'NVMe thermal guard: ' + bdf)


def descriptors(paths):
    need(str(DATA) in paths and str(stq.PACK) in paths, 'missing STQ stripe or original pack descriptor')
