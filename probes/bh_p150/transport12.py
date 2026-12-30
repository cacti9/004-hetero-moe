"""T412 T391: extend only the wall timeout/clock check, neither payload nor idle timeout."""
import hashlib,inspect,sys,types
from pathlib import Path
lab=Path(__file__).resolve().parents[2]

def client600(client):
    file=lab/'probes/engine_a/client.py'
    if Path(client.__file__).resolve()!=file or hashlib.sha256(file.read_bytes()).hexdigest()!='de0b37ba5358d8ef70133357ab6457640078d32a4b1802f86fb8170a9dc1a24e':raise RuntimeError('client drift')
    code=inspect.getsource(client.validate)+'\n'+inspect.getsource(client.main)
    for prefix,suffix in [('timeout=',',idle_timeout=150'),('clocks[0]<','*10**9')]:
        if code.count(prefix+'300'+suffix)!=1:raise RuntimeError('clock guard')
        code=code.replace(prefix+'300'+suffix,prefix+'600'+suffix)
    copy=types.SimpleNamespace(**vars(client));exec(compile(code,'T412-transport','exec'),vars(copy));return copy

if __name__=='__main__':
    sys.path.insert(0,str(lab/'.scratch/T391'));import workload as w
    w.need(w.sha(Path(w.__file__).read_bytes())=='cfb9e8e195c7843170323c1e135ce461325ef49608e7d5176782254088ee2469','workload')
    p=w.load();client=client600(w.client);client.suite=lambda:p;client.order=lambda mode:p['plans'][mode]
    client.main(sys.argv[1],int(sys.argv[2]))
