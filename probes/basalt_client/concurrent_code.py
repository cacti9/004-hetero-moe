"""Independent non-thinking ISTA streams using the T043 client."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bench

original=bench.payload
subjects=('weighted TTL cache','persistent priority queue','versioned key-value store','bounded worker pool',
          'filesystem snapshotter','SQLite migration runner','resource lease manager','HTTP response cache')

def payload(args,width,round_no,slot):
    nonce,body=original(args,width,round_no,slot)
    subject=subjects[(slot+round_no-1)%len(subjects)]
    body['messages'][0]['content']=f'''{nonce} is a case identifier, not part of the task.
Implement a thread-safe {subject} in Python 3 with type annotations, careful error handling, statistics, persistence, and a command-line interface. Include full documentation, examples, and at least 20 runnable unittest cases covering invalid input and concurrent access. Write a single complete module with standard library imports only. Output only Python code, no markdown.'''
    body.update(temperature=1.0,top_p=1.0,chat_template_kwargs={'enable_thinking':False})
    return nonce,body

if __name__=='__main__':
    bench.payload=payload
    raise SystemExit(bench.main())
