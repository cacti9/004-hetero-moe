"""T233: offline message/CB model, no SDK, no timed or hardware path."""
from collections import Counter
from itertools import groupby
import json
import random


def need(ok,why):
    if not ok:
        raise ValueError(why)


def slices(pair,span):
    # T134 pair and T104 tail: (activation, matrix, column) in launch order.
    banks = range(1+pair)
    gu = [('X',f'{e}{op}',n) for e in banks for op in ('G','U') for n in range(72)]
    down = [(f'H{e}',f'{e}D',n) for e in banks for n in range(160)]
    for cells,width,k in [(gu,110 if pair else 72,160),(down,110,72)]:
        for start in range(0,len(cells),width):
            wave = cells[start:start+width]
            domains = []
            for _,part in groupby(enumerate(wave),key=lambda z:(z[0]//span,z[1][0])):
                items = [item for i,item in part]
                need(len(set(src for src,_,_ in items))==1,'mixed H')
                domains.append(items)
            need(sum(map(len,domains))==len(wave),'owner count')
            yield k,domains


def tree(g):
    need(1<=g<=22,'group capacity')
    children = [tuple(c for c in (2*i+1,2*i+2) if c<g) for i in range(g)]
    need(sorted(c for row in children for c in row)==list(range(1,g)), 'tree membership')
    return children


def simulate(k,items,seed,fault=None):
    # One operation per scheduled reader / compute / delivery / ack. Inputs are
    # symbolic tags, so a stale page, old epoch or wrong source is detectable.
    g = len(items)
    children = tree(g)
    rng = random.Random(seed)
    src = items[0][0]
    need(len({a for a,_,_ in items})==1,'different source')
    stripes = [range(i*k//g,(i+1)*k//g) for i in range(g)]
    need([j for s in stripes for j in s]==list(range(k)),'partition')
    a = [[None]*k for _ in items]
    b = [[None]*8 for _ in items]
    sem = [[0]*4 for _ in items]
    if fault=='prior signal':
        sem[0][0]=1
    need(not any(map(any,sem)),'nonzero entry')
    b_owned = [False]*g
    published = [False]*g
    b_ready = [False]*g
    finished_pulls = [False]*g
    readq,atomq,ackq = [],[],[]
    reads,atoms = [0]*g,[0]*g
    count = Counter()
    epoch = seed+1

    def atomic(i,j,word):
        if fault=='missing signal' and i==1 and word==0:
            return
        atoms[i]+=1
        atomq.append((i,j,word))
        count['atomic']+=1

    def barrier(i,word):
        # Each node arrives only after its data drain. Fresh words per phase.
        while sem[i][word]<len(children[i]):
            yield False
        need(sem[i][word]==len(children[i]),'overshoot')
        if i:
            atomic(i,(i-1)//2,word)
            yield True
            while atoms[i]:
                yield False
            while not sem[i][word+1]:
                yield False
            need(sem[i][word+1]==1,'double release')
        for c in children[i]:
            atomic(i,c,word+1)
            yield True
        while atoms[i]:
            yield False

    def issue(i,kind,start,n,peer=None):
        reads[i]+=1
        need(reads[i]<=8,'read credits')
        readq.append((i,kind,start,n,peer))

    def fill_b(i,base):
        need(not b_owned[i] and not b_ready[i],'CB1 overcommit')
        b_owned[i]=True
        for j in range(8):
            issue(i,'B',base+j,1)

    def reader(i):
        # CB0 is reserved for K from the outset; peer writes never occur.
        for start in range(stripes[i].start,stripes[i].stop,8):
            for j in range(start,min(start+8,stripes[i].stop)):
                issue(i,'A',j,1)
            yield True
            while reads[i]:
                yield False
        fill_b(i,0)
        if fault=='extra reserve' and i==0:
            fill_b(i,8)
        yield True
        if g>1:
            yield from barrier(i,0)
        while reads[i]:
            yield False
        for offset in range(1,g):
            peer = (i+offset)%g
            for start in range(stripes[peer].start,stripes[peer].stop,32):
                issue(i,'peer',start,min(32,stripes[peer].stop-start),peer)
                yield True
                while reads[i]:
                    yield False
        finished_pulls[i] = True
        if g>1:
            yield from barrier(i,2)
        need(all(finished_pulls) and not any(r[1]=='peer' for r in readq),'early reclaim')
        published[i] = True
        b_ready[i] = True
        yield True
        for base in range(8,k,8):
            while b_owned[i]:
                yield False
            fill_b(i,base)
            yield True
            while reads[i]:
                yield False
            b_ready[i]=True
            yield True

    def compute(i):
        # Single tile accumulator lease (held even if waiting), one writer slot.
        _,matrix,n = items[i]
        nt = 72 if k==160 else 160
        dst = 0
        for base in range(0,k,8):
            while not published[i] or not b_ready[i]:
                yield False
            for j in range(base,base+8):
                need(a[i][j]==(epoch,src,j) and b[i][j%8]==(epoch,matrix,j*nt+n),'stale or wrong page')
                dst += 1
                a[i][j] = None
                b[i][j%8] = None
            b_ready[i]=b_owned[i]=False
            yield True
        need(dst==k and not any(a[i]+b[i]),'residual CB')
        count['one_output']+=1

    def deliver(queue):
        event = queue.pop(rng.randrange(len(queue)))
        if queue is atomq:
            i,j,word = event
            sem[j][word]+=1
            ackq.append(i)
        elif queue is ackq:
            atoms[event]-=1
        else:
            i,kind,start,n,peer = event
            if kind=='B':
                _,matrix,col = items[i]
                need(b_owned[i] and not b_ready[i] and b[i][start%8] is None,'CB1 alias')
                generation = epoch-int(fault=='stale B' and i==0 and start==0)
                b[i][start%8]=(generation,matrix,start*(72 if k==160 else 160)+col)
            else:
                for j in range(start,start+n):
                    need(a[i][j] is None and not published[i],'CB0 alias')
                    if kind=='peer':
                        need(j in stripes[peer] and not published[peer] and a[peer][j]==(epoch,src,j),'unsafe peer read')
                        a[i][j]=a[peer][j]
                    else:
                        a[i][j]=(epoch,src,j)
            reads[i]-=1

    actors = [fn(i) for i in range(g) for fn in (reader,compute)]
    while actors or readq or atomq or ackq:
        # Shuffle every sweep, with one delivery per queue; all runnable actors progress.
        work = actors + [q for q in (readq,atomq,ackq) if q]
        rng.shuffle(work)
        progress=False
        for actor in work:
            if isinstance(actor,list):
                deliver(actor)
                progress=True
            else:
                try:
                    progress |= next(actor)
                except StopIteration:
                    actors.remove(actor)
                    progress=True
        need(progress,'circular wait')
    need(not any(reads+atoms+b_owned+b_ready),'outstanding work')
    need(count['one_output']==g and count['atomic']==4*(g-1),'completion')
    for i,row in enumerate(sem):
        need(row==[len(children[i]),int(i!=0)]*2,'final semaphore state')


def cost(pair,span,shapes):
    out=Counter()
    groups=Counter()
    for k,domains in slices(pair,span):
        depth=0
        for items in domains:
            g=len(items)
            simulate(k,items,100+out['groups'])
            shapes.setdefault((k,g),items)
            groups[f'{k}x{g}']+=1
            d=g.bit_length()-1
            depth=max(depth,d)
            out.update(owners=g,groups=1,flat=2*g*(g-1),tree=4*(g-1),leader=2*(g-1),
                       pulls=(g-1)*sum(((j+1)*k//g-j*k//g+31)//32 for j in range(g)),
                       dram_a=k*512,peer=(g-1)*k*512,dram_b=g*k*1088)
        out.update(levels=4*depth,ready_levels=2*depth,waves=1)
    return dict(out,sizes=groups)


def main():
    shapes={}
    results={}
    for span in (11,22):
        for pair in (True,False):
            stats=cost(pair,span,shapes)
            results[f'{span}_{"pair" if pair else "tail"}']=stats
            require_count=2 if pair else 1
            need(stats['owners']==304*require_count and stats['dram_b']==37601280*require_count,'B count')
            need(stats['dram_a']+stats['peer']==17694720*require_count,'A count')
    need(results['11_pair']['flat']==11984 and results['11_pair']['pulls']==5996,'T226 reconciliation')
    for (k,g),items in shapes.items():
        for seed in range(8):
            simulate(k,items,seed)
    negatives={'prior signal':'nonzero entry','missing signal':'circular wait',
               'extra reserve':'CB1 overcommit','stale B':'stale or wrong page'}
    for fault,why in negatives.items():
        try:
            simulate(72,shapes[(72,6)],0,fault)
        except ValueError as exc:
            need(str(exc)==why,'unexpected failure')
        else:
            raise ValueError('fault accepted')
    print(json.dumps(dict(costs=results,shapes=len(shapes),
        schedules=8*len(shapes)+sum(r['groups'] for r in results.values()),negatives=len(negatives)),indent=2))


if __name__=='__main__':
    main()
