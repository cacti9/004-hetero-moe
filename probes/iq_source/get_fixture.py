"""T133 only. No discovery; default is offline verification of existing receipts."""
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2] / '.scratch/T133'
REV = '1589ebaad349c28fa53ee02584ff0b48c1728522'
SHA = 'd21bd1bb0ff01b653ff96d485b87cde9ad04d1d79dd9b601deb4a8c6ab3e9eab'
TOTAL = 7415462408
URL = f'https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214/resolve/{REV}/model-00003-of-00048.safetensors'
PREFIX = 'layers.0.ffn.experts.0.'
LIMIT = 19849224


class Stop(Exception):
    pass


def check(ok, message):
    if not ok:
        raise Stop(message)


def unique(items):
    obj = dict(items)
    check(len(obj) == len(items), 'duplicate header key')
    return obj


def plan(head, *, expected_count=2342):
    entries = json.loads(head, object_pairs_hook=unique)
    entries.pop('__metadata__', None)
    check(len(entries) == expected_count, 'index count')
    spans = []
    for item in entries.values():
        a, b = item['data_offsets']
        check(type(a) is type(b) is int and 0 <= a < b <= TOTAL-8-len(head), 'bounds')
        spans.append((a,b))
    end = 0
    for a,b in sorted(spans):
        check(a == end, 'header overlap or hole')
        end = b
    check(end + len(head) + 8 == TOTAL, 'shard size')
    requests = []
    for proj, n, k in [('w1',2304,5120), ('w3',2304,5120), ('w2',5120,2304)]:
        for kind, dtype, width in [('weight','I8',k//2), ('scale','F8_E8M0',k//32)]:
            name = proj+'.'+kind
            entry = entries[PREFIX+name]
            a,b = entry['data_offsets']
            check(entry['dtype'] == dtype and entry['shape'] == [n,width] and b-a == n*width, 'unexpected format '+name)
            requests.append((name,8+len(head)+a,b-a))
    check(sum(q[2] for q in requests) == 18800640, 'payload size')
    return requests


def stream(start, size, out, digest):
    end = start+size-1
    span = f'{start}-{end}'
    url = URL + f'?offset={start}'
    tags = {SHA}
    for hop in range(2):
        parsed = urlsplit(url)
        check(parsed.scheme == 'https' and re.fullmatch(r'huggingface\.co|(?:[a-z0-9-]+\.)+hf\.co', parsed.netloc), 'redirect host')
        conn = http.client.HTTPSConnection(parsed.netloc, timeout=45)
        try:
            conn.request('GET', parsed.path+'?'+parsed.query, headers={'Range':'bytes='+span,'Accept-Encoding':'identity','Connection':'close'})
            with conn.getresponse() as resp:
                h = resp.headers
                def one(key):
                    values = h.get_all(key, [])
                    check(len(values) <= 1, 'duplicate response field')
                    return values[0] if values else ''
                status = resp.status
                check(status == 206 or (not hop and status in (302,307)), 'status '+str(status))
                if not hop:
                    check(one('X-Repo-Commit') == REV, 'revision')
                    if status != 206:
                        check(one('X-Linked-Etag').strip('"') == SHA and one('X-Linked-Size') == str(TOTAL), 'linked object')
                        xet = one('X-Xet-Hash')
                        if re.fullmatch('[a-f0-9]{64}',xet):
                            tags.add(xet)
                        url = one('Location')
                        continue
                check(one('Content-Range') == f'bytes {span}/{TOTAL}', 'range mismatch')
                check(one('Content-Encoding').lower() in ('','identity'), 'encoding')
                length = one('Content-Length')
                transfer = one('Transfer-Encoding').lower()
                check((length == str(size) and not transfer) or (not length and transfer=='chunked'), 'framing')
                tag = one('ETag').strip('"')
                check(tag in tags, 'object tag')
                left = size
                while left:
                    data = resp.read(min(65536,left))
                    check(data and len(data)<=left, 'short body')
                    out.write(data)
                    digest.update(data)
                    left -= len(data)
                return tag
        finally:
            conn.close()
    raise Stop('redirect limit')


def run(online):
    os.umask(0o077)
    used = 0
    with (ROOT/'ranges.jsonl').open('a+' if online else 'r') as log:
        fcntl.flock(log,fcntl.LOCK_EX|fcntl.LOCK_NB)
        log.seek(0)
        old = iter(json.loads(line) for line in log)
        def record(obj):
            log.write(json.dumps(obj)+'\n')
            log.flush()
            os.fsync(log.fileno())
        def get(name, start, size):
            nonlocal used
            used += size
            check(used <= LIMIT and 0 <= start < start+size <= TOTAL, 'budget')
            path = ROOT/name
            req = dict(name=name,start=start,size=size,revision=REV,lfs=SHA)
            previous = next(old,None)
            if previous is not None:
                check(previous == req, 'ledger mismatch')
                receipt = next(old,None)
                if name=='length' and receipt=={'redirect_only':'length','consumed':0}:
                    previous = next(old,None)
                    if previous is None and online:
                        check(path.stat().st_size==0, 'nonempty range')
                        path.unlink()
                    else:
                        check(previous == req, 'ledger mismatch')
                        receipt = next(old,None)
            if previous is not None:
                check(receipt and receipt['done']==name and path.stat().st_size==size, 'incomplete: no retry')
                check(hashlib.sha256(path.read_bytes()).hexdigest()==receipt['sha256'], 'fixture digest')
            else:
                check(online and not path.exists(), 'no fresh authorization or already present')
                record(req)  # reserve the entire range irrevocably before any network I/O
                digest = hashlib.sha256()
                with path.open('xb') as out:
                    tag = stream(start,size,out,digest)
                    out.flush()
                    os.fsync(out.fileno())
                record(dict(done=name,sha256=digest.hexdigest(),etag=tag))
            print(name,size,flush=True)
            return path
        h = int.from_bytes(get('length',0,8).read_bytes(),'little')
        check(0 < h <= 1048576,'header cap')
        for args in plan(get('header',8,h).read_bytes()):
            get(*args)
        check(next(old,None) is None,'extra receipts')
        print('verified bytes',used)


if __name__ == '__main__':
    try:
        run(sys.argv[1:]==['--authorized-t133'])
    except Stop as err:
        sys.exit('stop: '+str(err))
    except Exception as err:
        sys.exit('stop: '+type(err).__name__)
