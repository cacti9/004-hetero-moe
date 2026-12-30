"""Only runnable in T266's isolated writable /src copy. Reject pin or location drift."""
from pathlib import Path
import hashlib
import os

if Path.cwd()!=Path('/lab') or not os.path.samefile('/lab/src','/src'):raise RuntimeError('sandbox')
base=Path('/src/src')
for name,digest in [('kernels/cpu/pool_native.cpp','4bbec5470bf9520db5021761cf62822e6476d3a95569d932add376064cb61daa'),
                    ('kernels/cpu/iq_avx512.cpp','4faa1ba8f4e3f4209f7ef7553fcd9fc9180ed153008ec756a80d284ad4eee394'),
                    ('kernels/cpu/pool.cpp','7eccb3e983c3e4bb99e506728993805bd8fa3cc83e8746b27f910d390235fd44'),
                    ('program/generate.cpp','7ec69238f3cdaf862e8b6297ec9f8f8401a6447b5c315bad3731c89af6600daf')]:
    src=base/name
    text=src.read_bytes()
    if src.is_symlink() or hashlib.sha256(text).hexdigest()!=digest:raise RuntimeError('source drift')
    text=text.decode('utf8')
    def hook(where,replacement):
        global text
        if text.count(where)!=1:raise RuntimeError('hook drift')
        text=text.replace(where,replacement)
    if src.name=='iq_avx512.cpp':
        text+='\n#include "/probe/impl.hpp"\n'
    else:
        text='#include "/probe/ledger.hpp"\n'+text
    if src.name=='pool_native.cpp':
        old='    native_down_rows(jf, j.blob, hq, j.nt, j.out, r0, r1);'
        hook(old,'''    if (lab266::range(jf, j.nt, j.blob, sb.ff[0], j.out[0], r0, r1, [] {
        static const bool isa = cpu_avx512_ok();
        return isa;
    }, [&] { native_down_rows(jf, j.blob, hq, j.nt, j.out, r0, r1); })) return;
'''+old)
        old='    // This worker owns the quantized activation until the ready store.'
        hook(old,'    lab266::state().prepare(jf, mjobs_[e].nt, sb.ff[0]);\n'+old)
    if src.name=='pool.cpp':
        old='    threads_.reserve((size_t) n_);'
        hook(old,'    lab266::state().pool(true);\n'+old)
        old='    for (auto& t : threads_) t.join();'
        hook(old,old+'\n    lab266::state().pool(false);')
        old='int ExpertPool::split_multi_batch(const NativeFmt& f, ExpertJobMulti* jobs, int nb, double& gu_share) {'
        hook(old,old+'''
    if (lab266::state().mode != lab266::Mode::disabled) {
        if (!jobs || nb < 1 || nb > kMaxSplitMulti) std::_Exit(114);
        for (int e = 0; e < nb; ++e) {
            const auto& j = jobs[e];
            lab266::state().enumerate(j.fmt ? *j.fmt : f, j.nt, split_multi_[e].ff[0], j.blob, j.out[0]);
        }
    }''')
    if src.name=='generate.cpp':
        hook('    return basalt::core::start_exit_code(basalt::program::generate::run(argc, argv));','''    const int result = basalt::core::start_exit_code(basalt::program::generate::run(argc, argv));
    if (result == 0) lab266::state().publish();
    return result;''')
    src.write_text(text)
