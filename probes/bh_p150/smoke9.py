"""T398. Public launcher + independent device-open witness across the whole session."""
import ctypes, http.client, json, os, selectors, signal, struct, subprocess as sp, sys, time
from pathlib import Path
lab=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(lab/'scripts'))
import p150_binding as binding
from install_p150 import need,sha


def monitor(cards):
    libc=ctypes.CDLL(None,use_errno=True)
    fd=libc.inotify_init1(os.O_NONBLOCK|os.O_CLOEXEC)
    need(fd>=0,'inotify')
    watches={libc.inotify_add_watch(fd,os.fsencode(b.node),0x20|0x400|0x800):b.serial for b in cards}
    need(min(watches)>0 and len(watches)==len(cards),'watch failure')
    def finish():
        opened=[]
        try:
            while True:
                data=os.read(fd,65536)
                pos=0
                while pos<len(data):
                    wd,mask,_,n=struct.unpack_from('iIII',data,pos)
                    pos+=16+n
                    need(mask==0x20 and wd in watches,'invalidated watch')
                    opened.append(watches[wd])
        except BlockingIOError:pass
        finally:os.close(fd)
        print('IN_OPEN serials',opened,flush=True)
        return opened
    return finish


def smoke(mode,serials,out):
    os.umask(0o077)
    cards=binding.resolve((binding.A,binding.B))
    expected=binding.resolve(serials)
    watch=monitor(cards)
    port=18948
    start=time.monotonic()
    server=sp.Popen([lab/'scripts/serve_p150.sh','--mode',mode,'--port',str(port)],cwd=lab,stdout=sp.PIPE,start_new_session=True)
    try:
        buf=b''
        with selectors.DefaultSelector() as sel:
            sel.register(server.stdout,selectors.EVENT_READ)
            while b'Ready:' not in buf:
                need(sel.select(max(0,start+460-time.monotonic())),'timeout')
                data=os.read(server.stdout.fileno(),4096)
                need(data,'early launcher exit')
                print(data.decode().strip(),flush=True)
                buf+=data
        ready=time.monotonic()-start
        session=Path(next(line[9:] for line in buf.decode().splitlines() if line.startswith('Session: ')))
        keyfile=session/'api-key'
        token=keyfile.read_text().strip()
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=100)
        body=dict(model='basalt',messages=[dict(role='user',content='What is 12 plus 7? Answer with just the number.')],temperature=0,max_tokens=32,chat_template_kwargs={'enable_thinking':False})
        conn.request('POST','/v1/chat/completions',json.dumps(body),{'Authorization':'Bearer '+token,'Content-Type':'application/json'})
        r=conn.getresponse()
        need(r.status==200 and json.loads(r.read(1000000))['choices'][0]['message']['content'].strip().rstrip('.')=='19','bad response')
        conn.close()
    finally:
        if server.poll() is None:server.send_signal(signal.SIGTERM)
        rc=server.wait(timeout=550)
        opens=watch()
        need(set(opens)==set(serials),'unexpected device access')
    binding.verify(cards)
    need(rc==0 and (session/'parked').exists() and not keyfile.exists(),'unclean exit')
    log,=session.glob('.cache/basalt/*/engine.log')
    text=log.read_text()
    need(all(b.log_line(i) in text for i,b in enumerate(expected)) and text.count('BH bound slot=')==len(expected),'binding')
    need(text.count('BH parked all opened cards')==1 and 'dropped 0,' in text,'park/drops')
    result=dict(mode=mode,ready_s=ready,total_s=time.monotonic()-start,status=r.status,session=str(session),log_sha=sha(log),nodes=[b.log_line(i) for i,b in enumerate(expected)],opens=opens,parked=True,exit=rc)
    with (out/(mode+'.json')).open('x') as f:json.dump(result,f)
    print(json.dumps(result))

if __name__=='__main__':
    if sys.argv[1:]==['dual']:
        need(sha(lab/'.scratch/T403/quality/complete.json')=='ad4b69f340ea8cb4d2c858bdbc5e4041122fded2241819b2d60af8307f86ee5e','quality receipt')
        for mode in ('speed2','ram2','iq2-dual'):
            smoke(mode,(binding.A,binding.B),lab/'.scratch/T403')
    elif not sys.argv[1:]:smoke('speed',(binding.A,),lab/'.scratch/T398')
    else:raise SystemExit('usage: smoke9.py [dual]')
