"""Make a derived source tree inside the private offline build; never writes the pin."""
from pathlib import Path
import hashlib
import os

if Path.cwd()!=Path('/lab') or not os.path.samefile('/lab/src','/src'): raise RuntimeError('sandbox')
base=Path('/src/src/kernels/cpu')
for name,digest in [('pool_native.cpp','4bbec5470bf9520db5021761cf62822e6476d3a95569d932add376064cb61daa'),
                    ('iq_avx512.cpp','4faa1ba8f4e3f4209f7ef7553fcd9fc9180ed153008ec756a80d284ad4eee394')]:
    src=base/name
    text=src.read_bytes()
    if src.is_symlink() or hashlib.sha256(text).hexdigest()!=digest:raise RuntimeError('source drift')
    text=text.decode('utf8')
    if name=='pool_native.cpp':
        text='#include "/probe/switch.hpp"\n'+text
        for before,insert in [('    const void* hq[MAXT];', '''    if (lab259::range(jf, j.nt, j.blob, sb.ff[0], j.out[0], r0, r1, [] {
        static const bool isa = cpu_avx512_ok();
        return isa;
    })) return;
'''),('    // This worker owns the quantized activation until the ready store.', '''    lab259::prepared(jf, mjobs_[e].nt, sb.ff[0]);
''')]:
            if text.count(before)!=1:raise RuntimeError('hook drift')
            text=text.replace(before,insert+before)
    else:
        text+='\n#include "/probe/impl.hpp"\n'
    src.write_text(text)
