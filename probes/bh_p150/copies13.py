"""Private MXFP4 tier only. Uniform dynamic base when no permanent GPU homes fit."""
import shutil,subprocess as sp
from build10 import change,compile_one,need,sha,base

def archive(wd,template,lines):
    old=base/'T411/build';ar=wd/'libexpert_tier.a';shutil.copyfile(old/ar.name,ar)
    def read(name,pin):
        p=old/name;need(sha(p)==pin,'T411 source drift');return p.read_text()
    init=read('expert_tier.cpp','44940a1565c721f8266b5f2c8ee0293e6aff502e03c36edaf1c9f1d8b334b6d5')
    ram=read('expert_tier_ram.cpp','ab4f8b840aeda472078a6c48fce6b17b8f359e5190447f78a58934a938444bf4')
    plan=read('expert_tier_plan.cpp','efafc6f5412641872ce31186ba4a6b04deb4146cd57a93f6666c44a56e456fe4')
    init=change(init,'    if (!open_base(per_layer_, err)) return false;', '''    if (bh_ && bh_->exclusive()) {
        // No weighted redistribution above the requested per-layer copy cap.
        if (cap_per_layer_ != 16 || per_layer_ > 16 || homes_.ram != 82) {
            err="unexpected T416 placement"; return false;
        }
        if (!homes_.main) {
            if (!s_.layer_weights.empty()) {err="weighted copies forbidden";return false;}
            // Base slots are themselves lendable copies. No second arena is needed.
            cap_per_layer_ = per_layer_;
        }
    }
    if (!open_base(per_layer_, err)) return false;''')
    ram=change(ram,'homes_.ram<66 || homes_.ram>84 || homes_.main<2','homes_.ram!=82 || homes_.main<0')
    ram=change(ram,'    if (!plan_ext(err) || !open_route(err)) return false;', '''    if (bh_ && bh_->exclusive() && !homes_.main) {
        if (per_layer_<6 || per_layer_>16 || owner_.size()!=size_t(40*per_layer_)) {
            err="T416 invalid dynamic base"; return false;
        }
        for (int l=0;l<40;l++) if(base_n(l)!=per_layer_) {err="T416 nonuniform base";return false;}
        std::fprintf(stderr,"BH copies13 base=%lld slots=%lld\\n",(long long)per_layer_,(long long)per_layer_);
    }
    if (!plan_ext(err) || !open_route(err)) return false;''')
    plan=change(plan,'    if (bh_ && bh_->exclusive() && std::getenv("BH_VERIFY") && ext_per_layer_>0) {','''    // Validate both base and extension when (re)attached, including base-only
    // after a prompt loan. During decode, lookup already rejects any BH ID.
    if (bh_ && bh_->exclusive()) {''')
    plan=change(plan,'        std::fprintf(stderr,"BH occupancy','''        if (!homes_.main && ext_per_layer_) return false;
        if (per_layer_+ext_per_layer_>16 || owner_.size()>640) return false;
        if (std::getenv("BH_VERIFY")) std::fprintf(stderr,"BH occupancy''')
    plan=change(plan,'bool ExpertTier::place_with_reloc(int layer, int e, bool allow_base, uint64_t stamp) {','''bool ExpertTier::place_with_reloc(int layer, int e, bool allow_base, uint64_t stamp) {
    if (bh_ && bh_->exclusive() && bh_->owns(layer,e)) return false;''')
    objs=[]
    for name,text in [('expert_tier.cpp',init),('expert_tier_ram.cpp',ram),('expert_tier_plan.cpp',plan)]:
        p=wd/name;p.write_text(text);objs.append(compile_one(template/'build',lines,template/'src/src/core'/name,p,wd))
    sp.run(['ar','rcs',ar,*objs],check=True);return ar
