"""T407: fork only the T404 outer queue. Preserve the device path, tier join and DSpark."""
import os,sys,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import build10 as b
from build10 import need,sha,change,here
stage=b.base/'T407'

def twin():
    loader=here/'loader10.inc'
    need(sha(loader)=='6971c4f69289ae9e827251128d913a40539a48c3ba1c8074a4263d43eb6f4b10','T404 source')
    s=loader.read_text();a=s.index('        Stripe buf');z=s.index('        for(auto& c:cards)',a)
    worker=s[a:z].replace('jobs','queue')
    worker=change(worker,'            if(i+1<queue.size())','            require(!cancel.load(),"other writer stopped");\n            if(i+1<queue.size())')
    return s[s.index('    std::shared_future'):a]+'''        static_assert(ndev==2);
        // Immutable queues. Each writer owns both buffers and all BARs for just one card.
        std::vector<Batch> queues[2];
        for(const auto& j:jobs) queues[j.card].push_back(j);
        std::atomic<bool> cancel{false};
        struct Stats {double stall,io,pack,wire;};
        auto writer=[&](int slot)->Stats {
          try {
            const auto& queue=queues[slot];require(queue.size()==100,"writer size");
            auto start=Clock::now();
'''+worker+'''            std::fprintf(stderr,"BH writer slot=%d stripes=100 elapsed_s=%.3f stall_s=%.3f write_s=%.3f\\n",
                         slot,std::chrono::duration<double>(Clock::now()-start).count(),stall,wire);
            return {stall,io,pack,wire};
          } catch(...) {cancel.store(true);throw;}
        };
        // Future destruction joins the other writer even on exceptional exit.
        auto second=std::async(std::launch::async,writer,1);
        const auto x=writer(0),y=second.get();
        double stall=x.stall+y.stall,io=x.io+y.io,pack=x.pack+y.pack,wire=x.wire+y.wire;
'''+s[z:]

def main():
    os.umask(0o077);stage.mkdir(mode=0o700)
    b.stage=stage
    b.peer(stage/'single',False)
    for mode in ('speed','ram','iq2'):b.build(mode,'fast')
    need((stage/'fast/speed/pin').read_text().strip()=='54a3f1a5f2d3dcd14897c7ee4030803304cbdf7983aae8d2e0e8dde231287c03','single control')
    d=stage/'dual';b.peer(d,True)
    need(sha(d/'global_peer.cpp')=='f446a4acd67fa83f5113c97b394710cdd745762d7164c36a41e428a36ce87bdb' and sha(d/'device.cpp')=='3feb6dd5bcd2d2a865a92701878903770e59d22c2bfe674fbdce80e4ab816ef8','T404 device')
    (d/'loader10.inc').write_text(twin())
    # A record is emitted only after all three independent ioctl words matched.
    s=(d/'device.cpp').read_text();mark='throw std::runtime_error("BH BAR4 readback");\n        }'
    s=change(s,mark,mark+'''\n        std::fprintf(stderr,"BH NOC fd=%d ch=%u offset=%llu bytes=%zu words=3\\n",impl_->fd,channel,(unsigned long long)offset,bytes);''')
    (d/'device.cpp').write_text(s)
    for name in ('device','global_peer'):
        b.sp.run([*b.flags,'-include','atomic','-DP150_DUAL','-c',name+'.cpp','-o',name+'.o'],cwd=d,check=True)
    for mode in b.DUAL:b.build(mode,'twin')

if __name__=='__main__':main()
