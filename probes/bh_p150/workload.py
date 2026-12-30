"""T378: independent real code review, debugging and factual prompts. No output execution."""
from pathlib import Path
import sys, json, hashlib
here=Path(__file__).resolve().parent
lab=here.parents[1]; sys.path[:0]=[str(lab),str(lab/'probes/engine_a')]
import client
from client import need, payload, blob, sha
folder=lab/'.scratch/T378'
file=folder/'prompts.json'
PIN='d5bd4643655c765fb76d79e32e37a2b04976875ea76ccf1da186496ba17ddaa0'

def build():
    from probes.ista_panel.panel import _codec
    tok,enc,*_=_codec()
    def tokens(prompt):
        text=enc.encode_messages([dict(role='user',content=prompt)],thinking_mode='chat',drop_thinking=True)
        return len(tok.encode(text,parse_special=True))
    rows={}
    def add(name,text,cap=128,criterion=None):
        n=tokens(text); need(n+cap<=8192,'context')
        v=dict(id=name,split='speed' if name[0]=='S' else 'test',cap=cap,seed=378,text=text,prompt_n=n,rubric=criterion)
        v['request_sha']=sha(blob(payload(v))); rows[name]=v
    add('S0','Write a full pure Python module implementing a bounded single-flight LRU memoizer, timeouts, expiry, error propagation, cancellation, instrumentation and thread-safe invalidation. Include complete docstrings, examples and twenty deterministic concurrency tests using the standard library. Start with imports. Return code only.',512)
    add('S1','Implement a complete production Python library for merging ordered, timestamped events from many asynchronous sources with independent watermarks, late events, stable ties, bounded backpressure, graceful cancellation and observable metrics. Give a documented typed API, all implementation code, a realistic example and at least 25 complete tests using unittest.IsolatedAsyncioTestCase. Output only the module source, starting at the imports.',1536)
    add('S2','I need a standalone Rust crate for a persistent copy-on-write B-tree map. Show complete safe Rust source, with insert, lookup, delete, node splitting, rebalancing, snapshot iteration, validation, custom error types, complexity notes, illustrated examples and at least 20 runnable unit tests. Do not omit implementation details. Start with the library source.',1536)
    def review(name,n,paths,question,criterion):
        docs='\n'.join('File '+p+':\n'+(lab/p).read_text() for p in paths)
        def content(m): return 'Review this repository excerpt. The final file may be truncated.\n'+docs[:m]+'\nEnd of excerpt.\n'+question+' Answer in two sentences.'
        lo,hi=0,len(docs)
        while lo<hi:
            m=(lo+hi+1)//2
            if tokens(content(m))<=n: lo=m
            else: hi=m-1
        need(tokens(content(lo))>=n-10,'excerpt too small'); add(name,content(lo),128,criterion)
    review('L2',2048,['probes/basalt_client/bench.py'], 'In check_usage, would a fully cached prompt pass if max_cached_tokens equals the prompt length? Identify the decisive condition.', 'No; cached must be strictly less than prompt length.')
    review('L8',8000,['probes/bh_p150/bh_peer.cpp','probes/basalt_client/bench.py','probes/bh_p150/run.py','probes/bh_p150/decode.cpp'], 'In BhP150Peer, what happens when a decode window contains more quarter entries than the decode ABI can hold? In the streaming client, which two counters must agree on cached input tokens?', 'Switch to prefill and compare usage.prompt_tokens_details.cached_tokens with timings.cache_n.')
    for i,(q,r) in enumerate([
      ('In a Python 3.12 program I built callbacks with fs = [lambda: i for i in range(3)]. What does [f() for f in fs] return and how should I capture each index instead?', '[2,2,2] and lambda i=i: i or equivalent early binding.'),
      ('PostgreSQL: I need all customers including those without paid orders. My LEFT JOIN orders o ON c.id=o.customer_id WHERE o.paid IS TRUE loses customers. Give the corrected join fragment and explain.', 'Move the paid predicate into LEFT JOIN ON to retain null-extended rows.'),
      ('Why might a Node.js 20 process exit before a pending Promise resolves even if the Promise was awaited inside an async function? Give a concrete example without top-level await.', 'A Promise alone does not keep event loop alive; example no active handles.'),
      ('In C++20 I store a pointer to v.front() of a nonempty std::vector<int>. I push another element. Precisely when does this invalidate the pointer, and what could I do before taking the pointer to prevent it for this one push?', 'Reallocation when size exceeds capacity; reserve size+1 before obtaining pointer.'),
      ('My Go worker uses for x := range jobs. After all jobs are sent I wait forever on a WaitGroup. What channel lifecycle error commonly causes this, and who should close the channel with several concurrent producers?', 'Range waits for close; coordinator closes once all producers are done.'),
      ('A service writes a replacement file and then renames it over the old path on Linux ext4. To protect against power loss, what two objects need fsync, and in what order relative to rename?', 'fsync file before rename, fsync containing directory after.'),
      ('Which two countries are separated by the Strait of Gibraltar, and which two bodies of water does it connect?', 'Spain, Morocco; Atlantic and Mediterranean.'),
      ('In what year did the Berlin Wall fall, and in what year did East and West Germany formally reunify?', '1989 then 1990.'),
      ('Which spacecraft made the first successful soft landing on Titan, and which mission carried it there?', 'Huygens on Cassini or Cassini-Huygens.'),
      ('What is the SI base unit of luminous intensity? How does it differ from the SI derived unit of luminous flux?', 'Candela vs lumen; flux per unit solid angle or lm = cd sr.'),
      ('Which treaty created the European Economic Community and in what year was it signed? Do not give the year it entered into force.', 'Treaty of Rome, 1957.'),
      ('What physical process makes the daytime sky blue and why does the same process redden the Sun near sunset?', 'Rayleigh scattering favors short wavelengths; longer path removes more blue from direct light.')]):
        add(('C' if i<6 else 'F')+str(i%6),q+' Answer briefly in at most three sentences.',128,r)
    names=list(rows);return dict(rows=rows,plans={'forward':names,'reverse':names[:3]+names[3:][::-1]})

def load():
    b=file.read_bytes();need(sha(b)==PIN,'T378 workload drift'); return json.loads(b)

if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        folder.mkdir(mode=0o700,exist_ok=True); p=build(); b=blob(p)
        with file.open('xb') as f:f.write(b)
        print(sha(b),[(k,v['prompt_n']) for k,v in p['rows'].items()])
    else:
        # Reuse authenticated request transport/validator only, not its tasks or scoring.
        p=load(); client.suite=lambda:p;client.order=lambda mode:p['plans'][mode]
        client.main(sys.argv[1],int(sys.argv[2]))
