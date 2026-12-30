import numpy as np
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('t243',Path(__file__).with_name('run.py'))
run=importlib.util.module_from_spec(spec); spec.loader.exec_module(run)
lib=run.a.library()
x=np.zeros((2,256),dtype='f'); x[1]=np.linspace(-3,4,256,dtype='f')
c,g=run.quant(x,lib)
assert np.isfinite(c).all() and np.isfinite(g).all()
assert not np.any(c[0]) and not np.any(g[0]) and np.any(c[1]!=g[1])
y=np.ones((2,6,run.N),dtype='f'); wt=np.full((2,6),.25,dtype='f')
p=y.copy(); p[:,2]=2
s=run.r.routed(y,wt); t=run.r.routed(p,wt)
np.testing.assert_array_equal(s,np.full_like(s,1.5))
np.testing.assert_array_equal(t,np.full_like(t,1.75))
print('synthetic quantization and ordered route checks passed')
