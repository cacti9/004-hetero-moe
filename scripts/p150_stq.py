"""Opt-in STQ 2.250-bpw profiles. No dependency on scratch files at serve time."""
import json
import os
import re
import stat
import subprocess as sp
from pathlib import Path
from install_p150 import DEST, need, sha, stamp

SOLO = 'stq225-stock'
DUAL = 'stq225-dual'
ALIAS = 'deepseek-v4.1-flash-1214-stq-2.25bpw'
PINS = {SOLO:'303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422',
        DUAL:'1e4b2e1117452e6dcd8e62c6d4be2320983b78a20854364f0d04126507065aa0'}
PACK = Path.home()/'ResourceVol/p150-stq225/DeepSeek-V4.1-Flash-1214-STQ-2.250bpw.basalt'
SEAL = DEST/'stq225-pack.json'
ACTIVE = DEST/'stq225-active.json'
RECEIPT = '67853dc4cb36056ff67367fcad29712098cd8ab7f8b3150450182e3636710ae5'
DIGEST = '970aba8080fb9cc0414af9ea0dc1790bdf2a9537a33a903c547645d4f7e95fb0'
AUDIT = '4b5a463ed6cead698bf8c0235b4800228dec2ef07f9c1993334c8ebb24011492'
FIRST = ('cf901bb768ff0833172bdd449a6d53a7f457d34f119d3a9b8e12c06f5f68dc75',
         '10f511880c7ff077689a63b4c06246fd72334092415daeff9930a2743d3d9777',
         '4495f4485333c46f74921584b18ff14577dda2cfdcca2bafb39f8b65d7169d2d',
         '1531675bf664bec19c4f412a5af101dd74c70569b2c28d8d32abd6f266db8ff5')
SPEED = 'c5f36550320d651d9d227fc8c497ae353cda6da737ebd16c4487762ee48e4a32'  # separate stock reverse receipt
LONG = 'f64071397d477ca6402ba7c74d2217c2fd2f8d59557f2bfb3cbc5841461128f2'
TIERS = ['--diag-tier-ram','140','--diag-tier-vram','54']


def commit():
    need(all(pin and re.fullmatch('[a-f0-9]{64}', pin) for pin in (AUDIT,SPEED,LONG)), 'STQ not qualified')
    return (json.dumps(dict(pins=PINS, receipt=RECEIPT, audit=AUDIT, first=FIRST, stock_reverse=SPEED, long=LONG,
                            bank='T400/dual_hot', tiers=TIERS), sort_keys=True)+'\n').encode()


def watch(watched, uuid):
    for path in (SEAL,ACTIVE,PACK):
        watched[path] = stamp(path)
    need(sha(SEAL) == RECEIPT and ACTIVE.read_bytes() == commit(), 'unknown STQ release')
    proof = json.loads(SEAL.read_bytes())
    need(sp.check_output(['findmnt','-nro','UUID','-T',str(PACK)], text=True, timeout=5).strip() == uuid == proof['uuid'], 'STQ filesystem')
    file, = proof['files']
    need(file['name'] == PACK.name and file['sha256'] == DIGEST and file['stamp'][1:] == watched[PACK][1:] and
         watched[PACK][2] == 334067602651 and stat.S_IMODE(PACK.stat().st_mode) == 0o600, 'STQ pack drift')
    directory = PACK.parent.lstat()
    need(directory.st_uid == os.getuid() and stat.S_IMODE(directory.st_mode) == 0o700, 'STQ pack directory')


def geometry(text, mode):
    """Check actual variable-width homes, extension fill, and per-layer peer exclusion."""
    need(mode in PINS and 'BH EXACT' not in text and 'BH occupancy' not in text, 'unexpected STQ diagnostics')
    def rows(pattern):
        return [tuple(map(int,x)) for x in re.findall(pattern,text)]
    (p,r,f,b), = rows(r'expert homes of 384 per layer: main card (\d+), second card 0, RAM (\d+), file (\d+); main card copies (\d+)')
    need(0 < p < 54 and r == 140 and p+r+f == 384 and not b, 'STQ homes')
    ext = rows(r'VRAM expert tier (\d+) of 384 experts per layer \((\d+) beside the prompt workspaces\)')
    need(ext and all(primary == p and p < n <= 54 for n,primary in ext), 'STQ extension')
    n = ext[0][0]
    seeds = rows(r'VRAM expert tier seed: (\d+) of (\d+) copy slots filled from the (\d+) experts a layer held in RAM')
    need(seeds and seeds[0] == (40*(n-p),40*(n-p),r), 'STQ seed fill')
    if mode == SOLO:
        need('BH ' not in text and 'GRID id=' not in text, 'unexpected peer')
        return p,n,r
    need(text.count('BH loaded width=75 bytes=59719680000 ') == 1 and
         sorted(re.findall(r'BH writer slot=(\d+) stripes=100 ',text)) == ['0','1'], 'STQ writers')
    need(text.count('BH STQ v8 RAM allocated=63669534720 homes=140 spare=1 per layer') == 1 and
         text.count(f'BH STQ v8 primary={p} copy_plan={n-p} cap=54\n') == 1, 'STQ budget')
    seeds = rows(r'BH seed L=(\d+) primary=(\d+) copies=(\d+) filled=(\d+) slots=(\d+) bytes=(\d+) capacity=(\d+) conflicts=0\n')
    need(len(seeds) == text.count('BH seed L=') == text.count('BH parity L=') == text.count('BH homes L=') == 40, 'STQ layers')
    for i,record in enumerate(seeds):
        layer,primary,copies,filled,count,used,capacity = record
        need((layer,primary,copies,filled,count) == (i,p,n-p,n,n) and 8523264*n <= used <= capacity <= 11288064*n, 'STQ seed widths')
        need(text.count(f'BH parity L={i} slot={i%2} first={75*(i//2)} count=75\n') == 1 and
             text.count(f'BH homes L={i} primary={p} ram={r} file={f-75} card=75 RAM_ranks={p}:54,130:{p+r+74}\n') == 1, 'STQ exclusive hole')
    return p,n,r
