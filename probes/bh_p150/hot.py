"""T388: extend the sealed T382 design in a separate checkout. No device operations."""
from pathlib import Path
import os,subprocess as sp,shutil
here=Path(__file__).resolve().parent
ns={'__file__':str(here/'global.py'),'__name__':'base'}
exec((here/'global.py').read_text().replace('T382','T388'),ns)
out=ns['out'];src=ns['src'];ds=ns['ds'];bh=ns['bh'];emit=ns['emit'];change=ns['change'];core=src/'src/core'
def edit(p,*pairs):
    s=p.read_text()
    for a,b in pairs:s=change(s,a,b)
    emit(p,s)

def build():
    os.umask(0o077);os.chdir(here.parents[1]);ns['prepare']();ns['dup']()
    h=src/'include/bh_peer.hpp'
    edit(h,('    void close();','''    bool exclusive() const noexcept;
    void account(bool pf,int t,int hits) noexcept;
    void close();'''))
    shutil.copyfile(h,out/'bh_peer.hpp')
    edit(out/'global_peer.cpp',('    int width;', '''    int width;
    bool hot=false;
    long long routes[2]{}, served[2]{}, bypass=0;'''),
         ('ids.resize(width*L);', '''hot=dir.ends_with("/T384/fp4_hot");
        require(hot || dir.ends_with("/T373/full"),"unknown bank");
        ids.resize(hot?first(L):width*L);'''),
         ('for(int r=0;r<width;r++) {\n                int e=ids[l*width+r];','for(int r=0;r<(hot?38-(l&1):width);r++) {\n                int e=ids[(hot?first(l):l*width)+r];'),
         ('base=off_t(l)*width*record;', 'base=(hot?first(l):off_t(l)*width)*record;'),
         ('for(int r=count;r<width;++r)', 'if(!hot) for(int r=count;r<width;++r)'),
         ('base,width*record,POSIX_FADV_DONTNEED','base,(hot?count:width)*record,POSIX_FADV_DONTNEED'),
         ('return s->ids[l*s->width+r];','''require(!s->hot || r<38-(l&1),"bank row");
    return s->ids[(s->hot?State::first(l):l*s->width)+r];'''),
         ('bool BhP150Peer::owns(','''bool BhP150Peer::exclusive() const noexcept { return s->hot; }
void BhP150Peer::account(bool pf,int t,int hits) noexcept {
    s->routes[pf]+=6LL*t; s->served[pf]+=hits;
    if(pf && t>2048) s->bypass+=6LL*t;
}
bool BhP150Peer::owns('''),
         ('        if(failure) std::rethrow_exception(failure);',r'''        if(failure) std::rethrow_exception(failure);
        std::fprintf(stderr,"BH exposure hot=%d decode=%lld/%lld prefill=%lld/%lld cutoff=%lld\n",int(hot),served[0],routes[0],served[1],routes[1],bypass);
        require(counts[0][0].pairs+counts[0][1].pairs==served[0]+served[1],"route accounting");'''))
    sp.run(['g++','-std=gnu++20','-O3','-march=x86-64-v4','-ffp-contract=off','-I'+str(here),'-I'+str(bh/'src'),'-I'+str(bh/'build'),'-c','global_peer.cpp','-o','global_peer.o'],cwd=out,check=True)
    edit(core/'expert_tier.cpp',('''for (int l = 0; l < 40; ++l) for (int r = 0; r < 75; ++r)
                if (bh_->expert(l, r) != ranked(l, r + 245) || bh_->owns(l,ranked(l,r+245)) != (r < 38-(l&1))) { err = "P150 profile mismatch"; return false; }''','''const int start=bh_->exclusive()?55:245;
            for (int l=0;l<40;++l) for (int r=0;r<384;++r) {
                const bool own=r>=start && r<start+38-(l&1);
                if (bh_->owns(l,ranked(l,r))!=own || (own && bh_->expert(l,r-start)!=ranked(l,r))) {
                    err="P150 profile mismatch"; return false;
                }
            }'''))
    edit(core/'expert_tier_ram.cpp',('''        for (int r = 0; r < n_expert_; ++r) {
            const int e = ranked(l, r);
            const size_t idx''','''        const bool hot=bh_ && bh_->exclusive();
        if(hot && (homes_.main!=30 || homes_.ram!=213 || homes_.file!=141 || !peers_.empty())) { err="unexpected hot geometry"; return false; }
        int place_rank=0;
        for (int r = 0; r < n_expert_; ++r) {
            const int e = ranked(l, r);
            if(hot && bh_->owns(l,e)) continue;
            const size_t idx'''),('base_n(l), r, stripe_share))','base_n(l), place_rank++, stripe_share))'),
         ('        most = std::max(most, (int) held.size());',r'''        if(hot) {
            const int count=38-(l&1);
            for(int r=0;r<384;r++) {
                const size_t j=(size_t)l*384+ranked(l,r);
                const bool ram=(r>=30 && r<55) || (r>=55+count && r<243+count);
                if((ram_idx_[j]>=0)!=ram || (res_[j]>=0)!=(r<30)) {err="bad exclusive home";return false;}
            }
            std::fprintf(stderr,"BH homes L=%d primary=%d ram=%zu file=%d card=%d RAM_ranks=30:54,%d:%d\n",l,n_main,held.size(),141-count,count,55+count,242+count);
        }
        most = std::max(most, (int) held.size());'''))
    edit(core/'expert_tier_direct.cpp',('auto place_one = [&](int e) {','auto place_one = [&](int e) {\n            if (bh_ && bh_->exclusive() && bh_->owns(l,e)) return;'))
    edit(core/'expert_tier_lookup.cpp',('        lk.experts[i] = e;','''        if(bh_ && bh_->exclusive() && bh_->owns(layer,e)) {err="hot ID leaked into lookup"; return false;}
        lk.experts[i] = e;'''))
    edit(ds/'ops_kernels_routed.cpp',('if (!bh || layer >= 40 || t > 6) return true;', '''if (!bh) return true;
        if (layer >= 40 || t>6) {err="unsupported BH decode";return false;}'''),('        if (!hits) return true;','        bh->account(false,t,hits);\n        if (!hits) return true;'))
    edit(ds/'prefill_ffn.cpp',('    if (!bh || il < 0 || il >= 40 || T <= 0 || T > 2048 || g_.n_used != 6 || g_.n_embd != 5120 ||','''    if (!bh) return true;
    if (T>2048) { bh->account(true,T,0); return true; }
    if (il < 0 || il >= 40 || T <= 0 || g_.n_used != 6 || g_.n_embd != 5120 ||'''),('has_share() || x == out || w == out) return true;','has_share() || x == out || w == out) {err="unsupported BH prefill";return false;}'),('        if (!hits) return true;','        bh->account(true,T,hits);\n        if (!hits) return true;'))
    edit(ds/'prefill_ffn_ahead.cpp',('''            if (src.dev || src.pinned || src.peer) continue;''','''            if (auto* bh=tier_->bh_peer(); bh && bh->exclusive() && bh->owns(l,e)) {
                if(src.dev || src.pinned || src.peer) throw std::runtime_error("duplicate hot home");
                if(layer_tokens_.at(l)<=2048) continue;
            }
            if (src.dev || src.pinned || src.peer) continue;'''))
if __name__=='__main__':build()
