"""T197 single-object HTTPS acquisition or private offline verification. No retry."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import resource
import shutil
import ssl
import stat
import struct
import sys
from urllib.parse import urlsplit

BASE = Path(__file__).resolve().parents[2]/'.scratch'
ROOT = BASE/'T197'
NAME = 'model-00003-of-00048.safetensors'
REV = '1589ebaad349c28fa53ee02584ff0b48c1728522'
TOTAL = 7415462408
SHA = 'd21bd1bb0ff01b653ff96d485b87cde9ad04d1d79dd9b601deb4a8c6ab3e9eab'
URL = f'https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214/resolve/{REV}/{NAME}?download=true'
BLOCK = 1<<20


class Reject(Exception):
    pass


def check(ok, label):
    if not ok:
        raise Reject(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stream(out):
    # Direct sockets, no cookie jar, user credentials, proxy or redirect handler.
    url = URL
    tags = {SHA}
    context = ssl.create_default_context()
    context.keylog_filename = None
    for hop in range(2):
        u = urlsplit(url)
        check(u.scheme == 'https' and re.fullmatch(r'huggingface\.co|(?:[a-z0-9-]+\.)+hf\.co', u.netloc)
              and u.path.startswith('/') and not u.fragment, 'redirect host')
        conn = http.client.HTTPSConnection(u.netloc, timeout=120, context=context)
        try:
            conn.request('GET', u.path+('?' + u.query if u.query else ''),
                         headers={'Accept-Encoding':'identity','Connection':'close'})
            with conn.getresponse() as r:
                def header(name):
                    values = r.headers.get_all(name, [])
                    check(len(values) <= 1, 'duplicate HTTP field')
                    return values[0] if values else ''
                if r.status not in (200,206,302,307):
                    raise Reject('HTTP '+str(r.status))
                if not hop:
                    check(header('X-Repo-Commit') == REV, 'revision')
                    if r.status in (302,307):
                        check(header('X-Linked-Etag').strip('"') == SHA and header('X-Linked-Size') == str(TOTAL), 'LFS')
                        xet = header('X-Xet-Hash')
                        if re.fullmatch('[0-9a-f]{64}',xet):
                            tags.add(xet)
                        url = header('Location')
                        continue
                check(r.status in (200,206), 'additional redirect')
                check(header('Content-Range') == ('' if r.status==200 else f'bytes 0-{TOTAL-1}/{TOTAL}'), 'extent')
                check(header('ETag').strip('"') in tags, 'object tag')
                check(header('Content-Encoding').lower() in ('','identity'), 'encoding')
                cl, te = header('Content-Length'), header('Transfer-Encoding').lower()
                check((cl == str(TOTAL) and not te) or (not cl and te=='chunked'), 'framing')
                count = 0
                digest = hashlib.sha256()
                while count < TOTAL:
                    data = r.read(min(BLOCK,TOTAL-count))
                    check(data and len(data) <= TOTAL-count, 'short or oversized')
                    check(out.write(data) == len(data), 'write')
                    digest.update(data)
                    count += len(data)
                    if count%(512*BLOCK)==0:
                        print('bytes',count,flush=True)
                check(not r.read(1) and digest.hexdigest()==SHA, 'EOF or SHA')
                return
        finally:
            conn.close()
    raise Reject('redirect limit')


def unique(pairs):
    d = dict(pairs)
    check(len(d)==len(pairs),'duplicate JSON key')
    return d


def reconcile(f):
    st = os.fstat(f.fileno())
    check(stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid() and stat.S_IMODE(st.st_mode)==0o600 and
          st.st_size == TOTAL and st.st_nlink==1,'file metadata')
    digest = hashlib.sha256()
    for data in iter(lambda:f.read(BLOCK),b''):
        digest.update(data)
    check(digest.hexdigest()==SHA,'disk SHA')
    def get(off,n):
        data = os.pread(f.fileno(),n,off)
        check(len(data)==n,'short local read')
        return data
    length = get(0,8)
    h, = struct.unpack('<Q',length)
    check(h==259112,'header length')
    head = get(8,h)
    check(sha(head)=='e5a97e1f5b744cbe4fa4f640947e22dafe2ffcfc21a2de6e8792f6503cddf3f4','header pin')
    entries = json.loads(head,object_pairs_hook=unique)
    entries.pop('__metadata__',None)
    raw = (BASE/'T126/official-model.safetensors.index.json').read_bytes()
    check(sha(raw)=='defec104573adef334cdd62afa003f4b939dbfdd5b027c1b429b040a6972e05e','index')
    index = json.loads(raw,object_pairs_hook=unique)['weight_map']
    check(len(entries)==2342 and set(entries)=={k for k,v in index.items() if v==NAME},'index coverage')
    end = 0
    for a,b in sorted(e['data_offsets'] for e in entries.values()):
        check(type(a) is type(b) is int and a==end and a<b<=TOTAL-h-8,'span')
        end = b
    check(end+h+8==TOTAL,'extent')
    ledger = (BASE/'T133/ranges.jsonl').read_bytes()
    check(sha(ledger)=='2951973f9fee149c5d7db2499535383fa12fd535f2254dfaabec20be43453efd','E0 ledger')
    pins = {r['done']:r['sha256'] for r in map(json.loads,ledger.splitlines()) if 'done' in r}
    def same(name,chunk):
        check(sha(chunk)==pins.pop(name) and (BASE/'T133'/name).read_bytes()==chunk,'E0 reconciliation')
    same('length',length)
    same('header',head)
    seen = set()
    size = 0
    for expert in range(384):
        for proj,n,k in [('w1',2304,5120),('w3',2304,5120),('w2',5120,2304)]:
            for suffix,dtype,width in [('weight','I8',k//2),('scale','F8_E8M0',k//32)]:
                name = proj+'.'+suffix
                key = f'layers.0.ffn.experts.{expert}.'+name
                seen.add(key)
                t = entries[key]
                a,b = t['data_offsets']
                check(t['dtype']==dtype and t['shape']==[n,width] and b-a==n*width,'L0 shape')
                size += b-a
                if expert==0:
                    same(name,get(8+h+a,b-a))
    check(not pins and len(seen)==2304 and size==7219445760 and
          seen=={k for k in index if k.startswith('layers.0.ffn.experts.')},'L0 coverage')
    after = os.fstat(f.fileno())
    check((st.st_ctime_ns,st.st_mtime_ns,st.st_size)==(after.st_ctime_ns,after.st_mtime_ns,after.st_size),'changed')
    return dict(file=NAME,revision=REV,bytes=TOTAL,sha256=SHA,tensors=len(entries),L0_tensors=len(seen),
                L0_bytes=size,T133_identical_ranges=8)


def main():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    online = sys.argv[1:]==['--authorized-t197']
    check(online or len(sys.argv)==1,'arguments')
    dest = ROOT/NAME
    partial = ROOT/'pending'
    if online:
        check(TOTAL+1<=7500000000 and shutil.disk_usage(BASE).free>TOTAL+(32<<30),'capacity')
        ROOT.mkdir(mode=0o700)  # exclusive, irreversible reservation; no retries
        with partial.open('xb') as out:
            stream(out)
            out.flush()
            os.fsync(out.fileno())
    st = ROOT.lstat()
    check(stat.S_ISDIR(st.st_mode) and stat.S_IMODE(st.st_mode)==0o700 and st.st_uid==os.geteuid(),'directory')
    with os.fdopen(os.open(partial if online else dest,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        record = reconcile(f)
    if online:
        os.link(partial,dest)
        partial.unlink()
        with (ROOT/'receipt.json').open('x') as log:
            print(json.dumps(record,sort_keys=True),file=log)
            log.flush()
            os.fsync(log.fileno())
        fd = os.open(ROOT,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    print('PASS',json.dumps(record,sort_keys=True))


if __name__=='__main__':
    try:
        main()
    except Reject as e:
        sys.exit('STOP: '+str(e))
    except Exception as e:
        import traceback
        sys.exit('STOP: '+type(e).__name__+' lines '+str([f.lineno for f in traceback.extract_tb(e.__traceback__)]))
