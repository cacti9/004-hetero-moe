"""Single long, non-thinking coding response using T043's validated SSE client."""
import json, os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bench

PROMPT = '''Write a complete standalone Python 3 module implementing a thread-safe, bounded, weighted LRU cache with per-item expiry, injectable monotonic clock, eviction callbacks outside locks, statistics, snapshot and restore, and get_or_compute with per-key single-flight. Include type annotations and docstrings. Follow the implementation with 20 comprehensive runnable unittest cases covering concurrency, invalidation and edge cases. Return only the full Python code, no markdown or summary. Start with imports.'''

def payload(args, width, round_no, slot):
    nonce, body = original_payload(args,width,round_no,slot)
    prefix=''
    if os.environ.get('LONG_CONTEXT')=='1':
        prefix='Historical cache workload examples for background only. Do not reproduce them.\n'+''.join(
            f'cache.put("item{i}", {i*7}, weight={1+i%9}, ttl={30+i%80})\n' for i in range(160))
    body['messages'][0]['content']=prefix+PROMPT
    body['chat_template_kwargs']={'enable_thinking':False}
    return nonce,body

original_payload=bench.payload
original_sse=bench.sse
chunks=[]
def sse(response,deadline):
    for data,observed in original_sse(response,deadline):
        if data and data!='[DONE]':
            for choice in json.loads(data).get('choices',[]):
                delta=choice.get('delta',{})
                if delta.get('reasoning_content'):raise ValueError('unexpected reasoning')
                chunks.append(delta.get('content') or '')
        yield data,observed

if __name__=='__main__':
    bench.payload=payload
    bench.sse=sse
    result=bench.main()
    Path('response.txt').open('x').write(''.join(chunks))
    raise SystemExit(result)
