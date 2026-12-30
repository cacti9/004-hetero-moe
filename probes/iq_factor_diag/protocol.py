"""Bounded abstract input-CB interleavings (reservation and consumption granularity = depth)."""
from functools import lru_cache


def check():
    # Model each CB as one whole-depth credit; distinguish free, reserved, live slab 0/1.
    producer = [('reserve',0),('reserve',1),('reserve',2),('fence',0),('push',2),('push',0),('push',1)]
    consumer = [('wait',2),('pop',2),('wait',0),('wait',1),('consume',0),('pop',0),('pop',1)]
    width=(512,320,4096)
    depth=(8,8,1)
    cursor=[0,0,0]
    pages=[[],[],[]]
    for slab in range(2):
        for cb in range(3):
            stride=width[cb]
            offsets=list(range(0,width[cb]*depth[cb],stride))
            assert len(offsets)==depth[cb]
            assert all(i%64==0 for i in offsets) and offsets[-1]+stride==width[cb]*depth[cb]
            assert cursor[cb]==0
            for slot,offset in enumerate(offsets):
                assert offset==cursor[cb]
                cursor[cb]+=stride
                pages[cb].append(8*slab+slot if cb!=2 else slab)
            cursor[cb]%=width[cb]*depth[cb]
    assert cursor==[0,0,0] and pages==[list(range(16)),list(range(16)),[0,1]]

    @lru_cache(None)
    def walk(p,c,state):
        if p==c==14:
            assert state==(-1,-1,-1)
            return 1
        paths=0
        for step,seq in ((p,producer),(c,consumer)):
            if step==14: continue
            slab,i=divmod(step,7)
            op,idx=seq[i]
            after=list(state)
            if op=='reserve':
                if state[idx]!=-1: continue
                after[idx]=-2
            elif op=='fence':
                assert state==(-2,-2,-2)
            elif op=='push':
                assert state[idx]==-2
                after[idx]=slab
            elif op=='wait':
                if state[idx]<0: continue
                assert state[idx]==slab
            elif op=='consume':
                assert state[:2]==(slab,slab)
            elif op=='pop':
                assert state[idx]==slab
                after[idx]=-1
            paths+=walk(p+(seq is producer),c+(seq is consumer),tuple(after))
        assert paths>0,'stuck input protocol'
        return paths
    paths=walk(0,0,(-1,-1,-1))
    print('input CB paths:',paths,'states:',walk.cache_info().currsize,flush=True)
