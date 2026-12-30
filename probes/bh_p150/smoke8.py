"""One authenticated local request followed by a foreground signal; never prints keys or answers."""
import json,signal,subprocess as sp,sys,os,time,http.client,selectors,hashlib
from pathlib import Path
lab=Path(__file__).resolve().parents[2];mode=sys.argv[1];sig=signal.Signals[sys.argv[2]]
assert __debug__ and mode in ('speed','ram','iq2') and sig in (signal.SIGTERM,signal.SIGINT)
os.umask(0o077);t=time.monotonic();p=sp.Popen([lab/'scripts/serve_p150.sh','--mode',mode],cwd=lab,stdout=sp.PIPE,start_new_session=True)
try:
    sel=selectors.DefaultSelector();sel.register(p.stdout,selectors.EVENT_READ);out=b''
    while b'Ready:' not in out:
        assert sel.select(max(0,t+480-time.monotonic())),'startup timeout'
        b=os.read(p.stdout.fileno(),4096);assert b,'launcher quit';out+=b;print(b.decode().strip(),flush=True)
    folder=Path(out.decode().splitlines()[0].removeprefix('Session: '));auth=folder/'api-key';assert auth.stat().st_mode&0o777==0o600
    ready=time.monotonic();key=auth.read_text().strip();assert len(key)==64
    def request(bearer):
        conn=http.client.HTTPConnection('127.0.0.1',18942,timeout=100)
        try:
            data=dict(model='basalt',messages=[dict(role='user',content='What is 12 plus 7? Answer with just the number.')],temperature=0,max_tokens=32,chat_template_kwargs={'enable_thinking':False})
            headers={'Content-Type':'application/json'}
            if bearer:headers['Authorization']='Bearer '+bearer
            conn.request('POST','/v1/chat/completions',json.dumps(data),headers);r=conn.getresponse();return r.status,r.read(1000000)
        finally:conn.close()
    status,_=request(None);assert status in (401,403),status
    ok,raw=request(key);assert ok==200,ok;v=json.loads(raw);choice,=v['choices'];assert choice['message']['content'].strip().rstrip('.')=='19', 'unexpected smoke answer'
    print('authenticated answer passed, sending',sig.name,flush=True)
finally:
    if p.poll() is None:p.send_signal(sig)
    ret=p.wait(timeout=550);print('launcher exit',ret,flush=True)
assert ret==0 and not auth.exists() and (folder/'parked').exists()
log,=folder.glob('.cache/basalt/*/engine.log');text=log.read_text();assert 'GRID id=1' not in text and text.count('BH parked all opened cards')==1 and text.count('basalt serve: prompt ')==1
r=dict(mode=mode,signal=sig.name,session=str(folder),ready=ready-t,total=time.monotonic()-t,anonymous=status,authenticated=ok,tokens=v['usage']['completion_tokens'],engine_sha256=hashlib.sha256(log.read_bytes()).hexdigest(),parked=True)
print(json.dumps(r));(lab/'.scratch/T396'/(mode+'.json')).write_text(json.dumps(r))
