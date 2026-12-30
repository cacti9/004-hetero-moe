"""T046: independent sampled coding requests, same resident Basalt server."""
import os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import long_code as code

phase=os.environ['WARM_PHASE']
subjects={'first':'LRU cache project: implement a thread-safe weighted TTL cache with single-flight loading, eviction callbacks and persistence.',
          'second':'Queue project: implement a thread-safe persistent priority task queue with retries, leases, delayed scheduling and dead letters.'}

def payload(*args):
    nonce,body=code.original_payload(*args)
    body['messages'][0]['content']=subjects[phase]+''' Write the complete Python 3 module with extensive documentation, type annotations, validation, debug statistics and an example CLI. Include at least 45 complete runnable unittest cases, with concurrency tests, property checks and detailed docstrings. Use only the standard library. Return one full Python source file starting with imports; no markdown and no prose outside code. Include all tests in full, not abridged or templated.'''
    body.update(temperature=1.0,top_p=1.0,chat_template_kwargs={'enable_thinking':False})
    return nonce,body

code.bench.payload=payload
code.bench.sse=code.sse
result=code.bench.main()
with Path(phase+'.txt').open('x') as f:f.write(''.join(code.chunks))
raise SystemExit(result)
