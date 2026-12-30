from pathlib import Path
from hashlib import sha256
import os
LAB=Path(__file__).resolve().parents[2]
BASE=LAB/'.scratch/T003/basalt'
ROOT=LAB/'.scratch/T348'
A='src/program/generate/adapter.cpp'
R='src/models/deepseek41/ops_kernels_routed.cpp'
H='include/basalt/gsq348.hpp'

def convert(path,digest,edits):
    src=(BASE/path).read_bytes()
    if sha256(src).hexdigest()!=digest: raise ValueError(path)
    s=src.decode()
    for old,new in edits:
        if s.count(old)!=1:raise ValueError(old)
        s=s.replace(old,new)
    return ('#include "basalt/gsq348.hpp"\n'+s).encode()

adapter=convert(A,'a62ed9eaede3ee6eeba712377a6accb11f51b426938f8c77daf70d39e8eb9ebb',[
    ('        return adapter_generate(started.sessions', '''        gsq348::begin(std::getenv("LAB348_CASE"), g_diag_serial_prompt && g_diag_logits && g_n_vocab==129280 &&
            o.diag_tier_frozen && sampler.greedy && o.tokens.size()==128 && o.tokens[0]==0 && o.max_new==1 &&
            o.images.empty() && oracle.empty() && !o.diag_teacher);
        return adapter_generate(started.sessions'''),
    ('                    r = sess.decode_window(one);','''                    gsq348::start(one.pos);
                    r = sess.decode_window(one);
                    if (r.ok()) gsq348::end();'''),
    ('        r = sess.decode_window(dr);','''        gsq348::start(dr.pos);
        r = sess.decode_window(dr);
        if (r.ok()) { gsq348::end(); gsq348::finish(); }''')])
old='    jw.raise();\n    tier_->mark_gap(st);\n    tier_->pump(-1, 3);\n    for (int k = 0; k < K; ++k) h_ids_[k] = kIdPending;'
routed=convert(R,'a9915d21bd7bc54c36b23a9d9358a9ae4b3d870d4c5cea36c42e5fb99a94d1fa',[(old,old.replace('    tier_->mark_gap(st);','''    if (gsq348::active()) {
        gsq348::visit(il, overlap_ok && !peer && tier_->frozen() && tl==il && K==6 &&
            g_.n_layers==40 && g_.n_expert==384 && g_.n_embd==5120 && g_.n_ff_exp==2304 &&
            g_.weight_scale==1.5f && (il!=0 || (!per_expert && el.gu_type==19 && el.d_type==19 &&
            el.blob_bytes==6912000 && g_.clamp_exp[0]==10.f)), h_ids_, h_x_, [&](float* dst){
                return w && cudaMemcpyAsync(dst,w,6*sizeof(float),cudaMemcpyDeviceToHost,st)==cudaSuccess &&
                    cudaStreamSynchronize(st)==cudaSuccess;
            });
    }
    tier_->mark_gap(st);'''))])
files={A:adapter,R:routed,H:Path(__file__).with_name('gsq348.hpp').read_bytes()}
os.umask(0o077); ROOT.mkdir()
text=''
for rel,data in sorted(files.items()):
    f=ROOT/'overlay'/rel;f.parent.mkdir(parents=True);f.write_bytes(data)
    text+=sha256(data).hexdigest()+'  '+rel+'\n'
(ROOT/'manifest').write_text(text)
print(sha256(text.encode()).hexdigest())
