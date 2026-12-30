"""Generate an opt-in private Basalt peer build from pinned, unmodified T003."""
from pathlib import Path
import os, shutil, subprocess
here=Path(__file__).resolve().parent
root=here.parents[1]
lab=root/'.scratch/T376'
orig=root/'.scratch/T003/basalt'
src=lab/'src'
os.umask(0o077)
assert subprocess.check_output(['git','-C',orig,'rev-parse','HEAD']).strip()==b'b9761d8d944888a0b8de5b568f7e4b24e1f1580d'
assert not subprocess.check_output(['git','-C',orig,'status','--porcelain'])
lab.mkdir(exist_ok=True)
if not src.exists(): shutil.copytree(orig,src,ignore=shutil.ignore_patterns('.git'))
model='src/models/deepseek41/'
def change(name,*pairs):
    data=(orig/name).read_text()
    for old,new,*count in pairs:
        assert data.count(old)==(count or [1])[0],(name,old,data.count(old))
        data=data.replace(old,new)
    if data!=(src/name).read_text(): (src/name).write_text(data)

def ds(name,*pairs): change(model+name,*pairs)
# Prefer a plain object link: do not propagate Basalt CUDA or fast math flags into bh-gsq.
shutil.copyfile(here/'bh_peer.hpp',src/'include/bh_peer.hpp')
obj=root/'.scratch/T368/bh-gsq-tp4/build'
objects=' '.join(str(obj/(n+'.o')) for n in ['bh_gsq_device','bh_gsq_quant','bh_peer'])
change('cmake/programs.cmake',('add_executable(basalt src/program/generate.cpp','add_executable(basalt '+objects+' src/program/generate.cpp'))
change('include/basalt/core/expert_tier.hpp',('#include "basalt/core/expert_cache.hpp"','#include "bh_peer.hpp"\n#include "basalt/core/expert_cache.hpp"'),
       ('    ~ExpertTier();','    ~ExpertTier();\n    p150::BhP150Peer* bh_peer() const { return bh_.get(); }'),
       ('    float* zero_row_ = nullptr;', '    std::unique_ptr<p150::BhP150Peer> bh_;\n    float* zero_row_ = nullptr;'))
change('src/core/expert_tier.cpp',('    if (!load_rank(err)) return false;', '''    if (!load_rank(err)) return false;
    if (const char* bank = std::getenv("BASALT_BH_BANK"); bank && s_.name == "deepseek41" && n_expert_ == 384) {
        if (n_layers_ != 40 || s_.n_embd != 5120 || s_.n_ff != 2304 || s_.top_k != 6 || s_.profile_layer_lo ||
            s_.route_tail_skip || s_.route_prior || s_.gpus.cards.size() != 1 || any_per_expert ||
            !s_.path.ends_with("DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt")) {
            err = "unexpected P150 model or topology"; return false;
        }
        for (const auto& el : s_.layers) if (el.clamp != 10.f) { err = "unexpected P150 clamp"; return false; }
        if (cudaMalloc((void**) &zero_row_, 5120 * 4) != cudaSuccess || cudaMemset(zero_row_, 0, 5120 * 4) != cudaSuccess) {
            err = "P150 zero row"; return false;
        }
        try {
            bh_ = std::make_unique<p150::BhP150Peer>(bank, 75, p150::BhP150Peer::Mode::dma0);
            for (int l = 0; l < 40; ++l) for (int r = 0; r < 75; ++r)
                if (bh_->expert(l, r) != ranked(l, r + 245)) { err = "P150 profile mismatch"; return false; }
        } catch (const std::exception& ex) { err = ex.what(); return false; }
    }'''))
change('src/core/expert_tier_lookup.cpp',('lk.dropped[i] = e == -1 && route_tail_skip_ > 0;', 'lk.dropped[i] = e == -1 && (route_tail_skip_ > 0 || bh_ != nullptr);'))
# The weight write precedes the existing ID publication on the same stream, including CUDA graph replay.
ds('layer_ops.hpp',('stage_ids(int n_tokens, const int32_t* ids, void* stream)', 'stage_ids(int n_tokens, const int32_t* ids, const float* weights, void* stream)'))
for name in ('session_step.cpp','session_batch.cpp'): ds(name,(', ids_, st);',', ids_, rw_, st);'))
ds('ops_kernels_internal.hpp',('    int32_t *h_ids = nullptr, *d_ids_host = nullptr;', '''    float *bh_w = nullptr, *bh_dw = nullptr, *bh_y = nullptr, *bh_dy = nullptr;
    int32_t *h_ids = nullptr, *d_ids_host = nullptr;'''),('void stage_ids(int T, const int32_t* ids, void* stream) override {','''void stage_ids(int T, const int32_t* ids, const float* weights, void* stream) override {
        if (tier_ && tier_->bh_peer() && T <= 6) copy_words(weights, sc_->bh_dw, T * g_.n_used, stream);'''))
ds('ops_kernels_attn.cpp',('    stage_ids(1, ids, stream);','    stage_ids(1, ids, w, stream);'),('        *c.h_join = 0;', '''        *c.h_join = 0;
        if (std::getenv("BASALT_BH_BANK") &&
            (!c.host((void**) &c.bh_w, 6 * 6 * 4, kMapped) || !c.host((void**) &c.bh_y, 6 * 5120 * 4, kMapped) ||
             cudaHostGetDevicePointer((void**) &c.bh_dw, c.bh_w, 0) != cudaSuccess ||
             cudaHostGetDevicePointer((void**) &c.bh_dy, c.bh_y, 0) != cudaSuccess)) return oom(err);'''))
ds('ops.hpp',('struct RowPtrs {','struct RowPtrs {\n    const float* bh;'),('struct WindowRowPtrs {','struct WindowRowPtrs {\n    const float* bh;'))
ds('ops.cu',('    out[i] = add ? s + add[i] : s;', '    if (r.bh) s += r.bh[i];\n    out[i] = add ? s + add[i] : s;'),('    out[(size_t) t * n + i] = add ?', '    if (r.bh) s += r.bh[(size_t) t * n + i];\n    out[(size_t) t * n + i] = add ?'))
# Snapshot selected pairs and suppress those slots in the tier BEFORE read_misses. The existing host join
# gates the weighted kernel, which reads the single mapped sum exactly once. Drain on any early return.
helper='''namespace {
struct BhJoin {
    p150::BhP150Peer* active = nullptr;
    float* dst = nullptr;
    bool begin(p150::BhP150Peer* bh, int layer, int t, int k, float* x, int32_t* ids, float* w, float* y, std::string& err) {
        if (!bh || layer >= 20 || t > 6) return true;
        if (!w || !y || k != 6 || t < 1) { err = "BH decode staging"; return false; }
        int32_t selected[36];
        int hits = 0;
        for (int r = 0; r < t*k; ++r) {
            if (ids[r] < 0 || ids[r] >= 384) { err = "BH route ID"; return false; }
            selected[r] = -1;
            if (bh->owns(layer,ids[r])) { selected[r] = ids[r]; ++hits; }
        }
        if (!hits) return true;
        try {
            if (bh->start(layer,t,x,selected,w,false) != hits) { err = "BH pair count"; return false; }
        } catch (const std::exception& ex) { err = ex.what(); return false; }
        active = bh; dst = y;
        for (int r = 0; r < t*k; ++r) if (selected[r] >= 0) ids[r] = -1;
        return true;
    }
    bool finish(std::string& err) {
        auto* bh = active; active = nullptr;
        try { if (bh) bh->finish(dst); } catch (const std::exception& ex) { err = ex.what(); return false; }
        return true;
    }
    ~BhJoin() { if (active) { std::string ignored; finish(ignored); } }
};
}  // namespace
'''
start='''    BhJoin bh;
    if (!bh.begin(tier_->bh_peer(), il, COUNT, K, h_x_, h_ids_, sc_->bh_w, sc_->bh_y, err)) return false;'''
ds('ops_kernels_routed.cpp',('// The routed experts of a window.',helper+'\n// The routed experts of a window.'),
   ('    await_ids(st, T * K);','    await_ids(st, T * K);\n'+start.replace('COUNT','T')),
   ('    if (!tier_->lookup(tl, h_ids_, K, lk, err))',start.replace('COUNT','1')+'\n    if (!tier_->lookup(tl, h_ids_, K, lk, err))'),
   ('    } else if (cpu || reading || on_peer) {','    } else if (cpu || reading || on_peer || bh.active) {',2),
   ('RowPtrs rp{};','RowPtrs rp{};\n    rp.bh = bh.active ? sc_->bh_dy : nullptr;',2),
   ('    jw.raise();','    if (!bh.finish(err)) return false;\n    jw.raise();',2))
for name in ('prefill_ffn.cpp','prefill_ffn_internal.hpp','prefill_ffn_ahead.cpp'):
    shutil.copyfile(orig/model/name,src/model/name)
subprocess.run(['patch','-p1','--batch','--forward','-i',here/'prefill.patch'],cwd=src,check=True)
