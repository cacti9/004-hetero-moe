#!/bin/bash
# Compile/link only. Never run a device-linked executable.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
root=$(cd ../.. && pwd -P)
python3 -IB - <<'PY'
from pathlib import Path
import hashlib,json
here=Path.cwd(); root=here.parents[1]; home=Path('/home/thebe'); bank=home/'p150-nano-bank'
def pin(path):return hashlib.sha256(path.read_bytes()).hexdigest()
assert pin(bank/'manifest.json')=='50a080ba2a99a1ec288bc66a826ed9fb2d33605f84b213039b59b550eee90562'
m=json.loads((bank/'manifest.json').read_bytes())
defines = {'PREFLIGHT':here/'preflight.py','GUARD_SHA':pin(here/'preflight.py'),'LOCK_PATH':home/'ResourceVol/p150-serving/device.lock','LEGACY_PATH':root/'.scratch/T368/device.lock'}
for i,c in enumerate('AB'):
    file=bank/(c+'.bin'); b=m['banks'][file.name]; assert not file.is_symlink() and file.stat().st_size==b['bytes']==25367150592
    assert b['ordinals']==list(range(i,28,2));defines[c+'_PATH']=file;defines[c+'_SHA']=b['sha256']
Path('bank_pins.hpp').write_text(''.join('#define NANO_'+key+' '+json.dumps(str(val))+'\n' for key,val in defines.items()))
PY
flags=(-std=c++20 -Wall -Wextra -Werror -fPIC -ffp-contract=off -O2 -DP150_DUAL -I../T481/bh/src -I../T482 -I../../probes/bh_p150)
g++ "${flags[@]}" -c bh_peer_nano.cpp -o bh_peer_nano.o
if [[ ${1:-all} == all ]]; then
  g++ -shared -Wl,-z,defs bh_peer_nano.o ../T482/{device,quant,firmware}.o -pthread -lcrypto -o check.so
  bash ../T484/relink.sh "$root/.scratch/T485/overlay" "$PWD/bh_peer_nano.o" "$root"/.scratch/T482/{device,quant,firmware}.o -lcrypto
  cd ../T484
  # install_root() walks up twice from /proc/self/exe. Keep the data tree
  # beside bin/ for both, never borrow data from the production installation.
  if [[ ! -e data ]]; then cp -a src/data .; fi
  diff -qr src/data data
  cp --reflink=auto bin/basalt bin/basalt-nano-stock
  cp --reflink=auto bin/basalt-nano bin/basalt-nano-dual
  cmp bin/basalt bin/basalt-nano-stock
  cmp bin/basalt-nano bin/basalt-nano-dual
  sha256sum bin/basalt-nano-{stock,dual} data/profiles/mistral5-72x512.prof data/draft-vocab/mistral5-mtp.txt > ../T490/runtime.sha256
  sha256sum -c ../T490/runtime.sha256
fi
