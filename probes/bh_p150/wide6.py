"""T388 fix: permit verification windows up to the engine's kMaxRows on hot arm only."""
from hot import *
import hashlib
os.umask(0o077)
assert hashlib.sha256((out/'bin/basalt').read_bytes()).hexdigest()=='65aacf9b4e0520820ee035cbd7180ee1a4ed4cac81c0f4dc220993d9cf2e3812'
old=out/'narrow';old.mkdir()
for f in ('audit-1798263164940428108','start.sha256','linked.sha256','serve.py','bin/basalt'):
    (out/f).rename(old/Path(f).name)
edit(out/'global_peer.cpp',('t<=(pf?2048:6)','t<=(pf?2048:64)'),('s->pf=pf || unique','s->pf=pf || t>6 || unique'))
edit(ds/'ops_kernels_internal.hpp',('tier_->bh_peer() && T <= 6','tier_->bh_peer() && T <= 64'))
edit(ds/'ops_kernels_attn.cpp',('c.bh_w, 6 * 6 * 4','c.bh_w, 64 * 6 * 4'),('c.bh_y, 6 * 5120 * 4','c.bh_y, 64 * 5120 * 4'))
p=ds/'ops_kernels_routed.cpp';s=p.read_text()
s=change(s,'if (layer >= 40 || t>6) {err="unsupported BH decode";return false;}', '''if (layer >= 40 || t>64) {err="unsupported BH decode L="+std::to_string(layer)+" t="+std::to_string(t);return false;}
        if (t>6 && !bh->exclusive()) {bh->account(false,t,0);return true;}''')
s=change(s,'[36]', '[384]',5);emit(p,change(s,'T <= 6) std::copy_n','T <= 64) std::copy_n'))
edit(ds/'merge_check.hpp',('count[7][40]', 'count[65][40]'),('return t<=6 &&','return t<=64 && (t<=6 || hit) &&'))
sp.run(['g++','-std=gnu++20','-O3','-march=x86-64-v4','-ffp-contract=off','-I'+str(here),'-I'+str(bh/'src'),'-I'+str(bh/'build'),'-c','global_peer.cpp','-o','global_peer.o'],cwd=out,check=True)
