import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import evaluate as e
import numpy as np

def test():
    u=np.zeros((10,384));u[:,2:5]=1;u[-8:,1]=1
    assert e.pick(u)==[2,3,4]
    rng=np.random.default_rng(359);x=rng.normal(size=(8,32))
    w=rng.normal(size=(2,32,32));d=rng.normal(size=(32,5120))
    b=2
    pages=e.page((w[0],x,b)); assert pages.shape==(2,32,32)
    z=np.stack([w*.5,w*.9]);codes={b:z};r=np.zeros((8,3));r[:6,:2]=.25;r[4:,2]=.75
    out=e.metrics(x,r,[(w,d,codes),(w,-d,codes),(w,d,codes)],b)
    assert out['visits']==[6,6,4] and out['coactive']==6
    # Direct per-row oracle. First two cancel regardless of precision or arm.
    def ref(h,a):
        gate=(h@a[0]).clip(max=10);up=(h@a[1]).clip(-10,10)
        return (gate*up/(1+np.exp(-gate)))@d
    for name,(g,v) in e.ARMS.items():
        expected=sum(np.dot(t,t) for t in [.75*(ref(h,[z[g,0],z[v,1]])-ref(h,w)) for h in x[4:]])
        np.testing.assert_allclose(out['sse'][name],expected,rtol=1e-10)
    assert e.summary([out]*4)['decision']=='pass'
    assert e.summary([e.metrics(x,r*0,[(w,d,codes)]*3,b)]*4)['decision']=='insufficient'
    print('PASS training-only selection, code roundtrip, cancellations, per-arm oracle and support')

if __name__=='__main__':test()
