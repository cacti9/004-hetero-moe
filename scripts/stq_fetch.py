#!/usr/bin/env python3
"""Anonymous, bounded one-expert extraction. Run only with operator approval."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import http.client
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import ssl
import subprocess
import sys
import time
from urllib.parse import quote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '.scratch/T014'
TOOLS = ROOT / '.scratch/T003/basalt'
BASALT_REV = 'b9761d8d944888a0b8de5b568f7e4b24e1f1580d'
HUB = 'https://huggingface.co'
REPO = 'florian862-art/DeepSeek-V4.1-Flash-1214-STQ-Basalt'
STEM = 'DeepSeek-V4.1-Flash-1214-STQ-1.750bpw'
CAP = 32 << 20
OVERHEAD = 256 << 10
CATALOG_MAX = 1 << 20
CHUNK = 64 << 10
REDIRECTS = {301, 302, 303, 307, 308}
REV_RE = re.compile(r'[0-9a-f]{40}')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, data):
    tmp = path.with_name(path.name + '.tmp')
    with tmp.open('wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)
    sync_dir(path.parent)


def save_json(path, data):
    atomic(path, (json.dumps(data, indent=2) + '\n').encode())


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Ledger:
    """Hold an exclusive lock for the run; commit a worst-case charge before each hop.

    Settle to measured TCP recv bytes plus any indeterminate recv allowance on
    exit. Process loss leaves the whole reservation charged.
    """
    def __init__(self, path):
        self.path = path
        self.state = json.loads(path.read_bytes()) if path.exists() else {'cap': CAP, 'charged': 0, 'requests': []}
        need(self.state['cap'] == CAP and isinstance(self.state['charged'], int) and
             0 <= self.state['charged'] <= CAP and
             self.state['charged'] == sum(r['charged'] for r in self.state['requests']), 'invalid budget ledger')

    @contextmanager
    def request(self, host, label, size, interval):
        reserve = size + OVERHEAD
        need(reserve <= CAP - self.state['charged'], 'remaining cumulative TLS budget cannot reserve next request')
        rec = {'host': host, 'purpose': label, 'range': interval, 'status': None, 'body_bytes': 0,
               'charged': reserve, 'reserved': reserve, 'result': 'unsettled'}
        self.state['requests'].append(rec)
        self.state['charged'] += reserve
        save_json(self.path, self.state)
        meter = Meter(reserve, rec)
        try:
            yield meter
            rec['result'] = 'ok'
        except BaseException as err:
            rec['result'] = type(err).__name__
            raise
        finally:
            self.state['charged'] -= reserve - meter.received
            rec['charged'] = meter.received
            save_json(self.path, self.state)


class Meter:
    def __init__(self, limit, record):
        self.limit, self.record, self.received = limit, record, 0

    def recv(self, sock, size):
        n = min(size, self.limit - self.received)
        need(n > 0, 'request reached its TLS download reservation')
        # Debit first: a signal or exception between recv and its return must
        # never cause a refund for bytes whose delivery we cannot determine.
        self.received += n
        data = sock.recv(n)
        self.received -= n - len(data)
        return data


class TLSReader(io.RawIOBase):
    def __init__(self, conn):
        self.conn = conn

    def readable(self):
        return True

    def readinto(self, buffer):
        at = 0
        while at < len(buffer):
            data = self.conn.work(self.conn.tls.read, len(buffer) - at)
            if not data:
                break
            buffer[at:at + len(data)] = data
            at += len(data)
        return at


class TLS:
    """SSL MemoryBIO keeps all raw HTTPS ingress (even handshakes) under Meter."""
    def __init__(self, sock, context, host, meter, deadline):
        self.sock, self.meter, self.deadline = sock, meter, deadline
        self.incoming, self.outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        self.tls = context.wrap_bio(self.incoming, self.outgoing, server_hostname=host)

    def timeout(self):
        remain = self.deadline - time.monotonic()
        if remain <= 0:
            raise TimeoutError('HTTPS request deadline')
        self.sock.settimeout(min(15, remain))

    def flush(self):
        while self.outgoing.pending:
            self.timeout()
            self.sock.sendall(self.outgoing.read())

    def work(self, op, *args):
        while True:
            try:
                result = op(*args)
            except ssl.SSLWantReadError:
                self.flush()
                self.timeout()
                data = self.meter.recv(self.sock, CHUNK)
                if data:
                    self.incoming.write(data)
                else:
                    self.incoming.write_eof()
            except ssl.SSLWantWriteError:
                self.flush()
            else:
                self.flush()
                return result

    def makefile(self, *_args, **_kwargs):
        # Unbuffered HTTP reader: no plaintext body reads while parsing headers.
        return TLSReader(self)


def endpoint(url):
    u = urlsplit(url)
    h = u.hostname
    need(u.scheme == 'https' and h is not None and u.username is None and u.password is None and
         u.port in (None, 443) and not u.fragment and
         (h in ('huggingface.co', 'cdn-lfs.huggingface.co', 'cdn-lfs.hf.co', 'transfer.xethub.hf.co',
                'cas-bridge.xethub.hf.co', 'us.aws.cdn.hf.co') or
          re.fullmatch(r'(?:cdn-lfs|cas-bridge)(?:-[a-z0-9-]+)?\.hf\.co', h)), 'refused redirect host or URL')
    target = (u.path or '/') + (('?' + u.query) if u.query else '')
    need(all(0x21 <= ord(c) <= 0x7e for c in target), 'invalid request target')
    return h, target


def single(headers, key, default=None):
    values = headers.get_all(key) or []
    need(len(values) <= 1, f'duplicate {key}')
    return values[0].strip() if values else default


class Fetcher:
    def __init__(self, ledger):
        self.ledger = ledger
        # Do not consult SSLKEYLOGFILE or use proxy/Hub login configuration.
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.context.load_default_certs()

    def get(self, url, label, dest, *, maximum=None, start=None, size=None, total=None):
        ranged = start is not None
        ceiling = size if ranged else maximum
        need(ceiling > 0 and (not ranged or start >= 0 and (total is None or start + size <= total and size < total)),
             'invalid range or response bound')
        interval = [start, start + size - 1] if ranged else None
        for hop in range(6):
            host, target = endpoint(url)
            headers = [f'GET {target} HTTP/1.1', f'Host: {host}', 'Accept-Encoding: identity',
                       'User-Agent: stq-sample/1', 'Connection: close']
            if ranged:
                headers += [f'Range: bytes={interval[0]}-{interval[1]}']
            req = ('\r\n'.join(headers) + '\r\n\r\n').encode('ascii')
            with self.ledger.request(host, label, ceiling, interval) as meter:
                deadline = time.monotonic() + 90
                with socket.create_connection((host, 443), timeout=10) as sock:
                    tls = TLS(sock, self.context, host, meter, deadline)
                    tls.work(tls.tls.do_handshake)
                    need(tls.work(tls.tls.write, req) == len(req), 'short HTTPS request write')
                    res = http.client.HTTPResponse(tls, method='GET')
                    with res:
                        res.begin()
                        meter.record['status'] = res.status
                        if res.status in REDIRECTS:
                            location = single(res.headers, 'Location')
                            need(location and hop < 5, 'redirect missing Location or exceeded hop limit')
                            url = urljoin(url, location)
                            meter.record['redirect_host'] = urlsplit(url).hostname
                            endpoint(url)
                            # Do not drain a redirect response body.
                            continue
                        if ranged:
                            need(res.status == 206, f'{label}: ranges unsupported/refused (HTTP {res.status}); no body read')
                            value = single(res.headers, 'Content-Range', '')
                            match = re.fullmatch(r'bytes ([0-9]+)-([0-9]+)/([0-9]+)', value)
                            need(match is not None, f'{label}: invalid Content-Range; no body read')
                            a, b, file_bytes = map(int, match.groups())
                            need([a, b] == interval and b < file_bytes and size < file_bytes and (total is None or total == file_bytes),
                                 f'{label}: unexpected Content-Range; no body read')
                        else:
                            need(res.status == 200, f'{label}: HTTP {res.status}; no body read')
                            file_bytes = None
                        need(single(res.headers, 'Content-Encoding', 'identity').lower() == 'identity', 'unexpected Content-Encoding')
                        length = single(res.headers, 'Content-Length')
                        need(length is None or re.fullmatch(r'[0-9]+', length), 'invalid Content-Length')
                        length = int(length) if length is not None else None
                        coding = single(res.headers, 'Transfer-Encoding')
                        if ranged:
                            need(coding is None and length == size, f'{label}: require exact Content-Length and no transfer coding')
                        else:
                            need(coding is None or (coding.lower() == 'chunked' and length is None), 'unsupported metadata framing')
                            need(length is None or length <= ceiling, 'metadata exceeds body bound')
                        limit = length if length is not None else ceiling
                        digest = hashlib.sha256()
                        left = limit
                        while left:
                            block = res.read(min(left, CHUNK))
                            if not block:
                                break
                            meter.record['body_bytes'] += len(block)
                            dest.write(block)
                            digest.update(block)
                            left -= len(block)
                        need(length is None or left == 0, f'{label}: short response body')
                        # For unframed/chunked catalog reads, reject a body reaching
                        # the bound instead of reading extra to distinguish equality.
                        need(length is not None or left != 0, 'metadata reached body bound')
                        return file_bytes, digest.hexdigest()
        raise ValueError('redirect limit')


def catalog(fetch):
    path = OUT / 'source.json'
    if path.exists():
        result = json.loads(path.read_bytes())
    else:
        data = io.BytesIO()
        _, checksum = fetch.get(f'{HUB}/api/models/{REPO}', 'Hub revision catalog', data, maximum=CATALOG_MAX)
        obj = json.loads(data.getvalue())
        need(obj.get('id', obj.get('modelId')) == REPO, 'unexpected Hub repo ID')
        result = {'repo': REPO, 'revision': obj['sha'], 'catalog_sha256': checksum,
                  'files': sorted(row['rfilename'] for row in obj['siblings'])}
        need(REV_RE.fullmatch(result['revision']), 'Hub did not return a full commit SHA')
        save_json(path, result)
        atomic(OUT / 'catalog.json', data.getvalue())
    need(result['repo'] == REPO and REV_RE.fullmatch(result['revision']), 'invalid cached source pin')
    files = result['files']
    # The pinned public catalog labels this rate "-v2"; do not fall back
    # to a different bitrate or choose silently between competing editions.
    allowed = {stem + suffix for stem in (STEM, STEM + '-v2') for suffix in ('.basalt', '-01.basalt')}
    candidates = [f for f in files if PurePosixPath(f).name in allowed]
    need(len(candidates) == 1, f'expected one exact single-file pack or first part, found {candidates!r}')
    return result, candidates[0]


def load_tools(decode):
    paths = ['tools/model_file.py']
    if decode:
        paths += ['tools/convert/stq.py', 'tools/convert/exl3.py']
    for path in paths:
        pinned = subprocess.check_output(['git', '-C', str(TOOLS), 'show', f'{BASALT_REV}:{path}'])
        need(pinned == (TOOLS / path).read_bytes(), f'local tool differs from pinned Basalt revision: {path}')
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(TOOLS / 'tools'), str(TOOLS / 'tools/convert')]
    import model_file
    return model_file


def parse_header(m, data, total, index=0, first=None):
    need(len(data) == m.HEADER_BYTES, 'short Basalt header')
    magic, version, n, file_bytes, part, extra, _, pid = m.HEADER.unpack_from(data)
    need(magic == m.MAGIC and part == index and file_bytes == total and file_bytes >= m.HEADER_BYTES and
         ((version == m.LEGACY_VERSION and extra == 0) or (version == m.VERSION and 0 < extra < m.MAX_PARTS)),
         'unexpected Basalt header identity or size')
    end = m.HEADER.size + n * m.ENTRY.size
    need(0 < n <= m.MAX_SECTIONS and end + (extra if index == 0 else 0) * m.PART.size <= len(data), 'section table out of bounds')
    sizes = [file_bytes]
    if index == 0:
        for i in range(extra):
            span, part_pid = m.PART.unpack_from(data, end + i * m.PART.size)
            need(span >= m.HEADER_BYTES and part_pid == pid, 'later part table mismatch')
            sizes.append(span)
    else:
        need(first is not None and (version, pid, extra, file_bytes) == (first[0], first[1], len(first[2]) - 1, first[2][index]),
             'later part header mismatch')
        sizes = first[2]
    table = {}
    for i in range(n):
        name, off, length, digest, pt, _ = m.ENTRY.unpack_from(data, m.HEADER.size + i * m.ENTRY.size)
        name = name.rstrip(b'\0').decode('ascii')
        need(re.fullmatch(r'[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*', name) and
             all(p not in ('.', '..') for p in name.split('/')) and name not in table and pt <= extra and (not index or pt == index) and
             off >= m.SECTION_ALIGN and off % m.SECTION_ALIGN == 0 and off + length <= sizes[pt],
             f'invalid Basalt section entry: {name!r}, part {pt}, offset {off}, size {length}')
        table[name] = (pt, off, length, digest)
    prev_end = {}
    for pt, off, length, _ in sorted(table.values()):
        need(off >= prev_end.get(pt, 0), 'overlapping Basalt sections')
        prev_end[pt] = off + length
    if index:
        need(table == {name: row for name, row in first[3].items() if row[0] == index}, 'later part section table differs')
    elif extra:
        need(pid == m.pack_id_of([(name, *row) for name, row in table.items()]), 'multipart pack ID does not match table')
    else:
        need(pid == bytes(32), 'unexpected single-file pack ID')
    return version, pid, sizes, table


def rate(type_id):
    if 192 <= type_id <= 212:
        return 24 + 2 * (type_id - 192), 16
    if 213 <= type_id <= 216:
        return 16 + 2 * (type_id - 213), 16
    if 217 <= type_id <= 227:
        return 44 + 2 * (type_id - 217), 18
    raise ValueError(f'not a PAIR1 type: {type_id}')


def sample_spec(meta, raw_layout, experts_size):
    g = meta['geometry']
    E, F, layers, experts = (int(g[k]) for k in ('embedding_length', 'expert_feed_forward_length', 'block_count', 'expert_count'))
    need(meta['arch'] == 'deepseek41' and meta['name'] in (STEM, STEM + '-v2') and
         0 < E <= 16384 and 0 < F <= 16384 and E % 128 == F % 128 == 0 and
         0 < layers <= 512 and 0 < experts <= 4096, 'unexpected model identity or geometry')
    if 'stq' in meta:
        source = 'meta.stq'
        stq = meta['stq']
        window = str(stq['window'])
        books = {'16': 'pair1-w16-v1', '18': 'pair1-w18-v1', '16+18': 'pair1-w16+w18-v1'}
        need(window in books and stq['codebook'] == books[window] and stq['codebook_digest'] == 'c089b4eb' and
             stq['format'] == 'stq pair1 (v8 per-expert)' and
             str(stq['router_order']).startswith('canonical base BF16 order'), 'unexpected meta.stq schema')
    else:
        # The published -v2 pack puts the format identity in checkpoint.experts.
        # It does not stamp a table digest or a canonical-router assertion here.
        source = 'meta.checkpoint.experts'
        stq = meta['checkpoint']['experts']
        window = '16'
        need(stq['format'] == 'stq_pair1_v8' and stq['codebook'] == 'pair1-w16-v1', 'unexpected checkpoint expert schema')
    need(stq['tile_order'] == 'pair_major' and abs(float(stq['avg_bpw']) - 1.750) < 0.005, 'unexpected STQ identity or average bpw')
    lines = raw_layout.decode('ascii').splitlines()
    layout_header = re.fullmatch(r'# experts v8: layer gu_type d_type offset (?:max_blob_bytes|slot_bytes) up_type '
                                 r'\(n_expert ([0-9]+), total ([0-9]+)\)', lines[0]) if lines else None
    need(layout_header is not None and tuple(map(int, layout_header.groups())) == (experts, experts_size), 'invalid v8 layout header')
    rows = [s.split() for s in lines if s.strip() and not s.lstrip().startswith('#')]
    need(len(rows) == layers * (experts + 1), 'layout row count mismatch')
    rel = 0
    total_n = 0
    windows = set()
    sample = None
    for l in range(layers):
        p = l * (experts + 1)
        layer, lgu, ld, base, maximum, lup = map(int, rows[p])
        need(layer == l and base == rel and lgu == lup, 'layout layer ID/base mismatch')
        layer_max = 0
        max_types = None
        for e in range(experts):
            row = rows[p + e + 1]
            need(len(row) == 7 and row[0] == 'e', 'malformed expert row')
            layer, index, gt, dt, ut, size = map(int, row[1:])
            need(layer == l and index == e and gt == ut, 'layout expert ID/type mismatch')
            ng, wg = rate(gt)
            nd, wd = rate(dt)
            G, D = E * F * ng // 128, E * F * nd // 128
            need(size == 2 * G + D + 6 * (E + F) and rel + size <= experts_size, 'expert blob length/bounds mismatch')
            total_n += 2 * ng + nd
            windows.update((wg, wd))
            if size > layer_max:
                layer_max, max_types = size, (gt, dt)
            if l == e == 0:
                sample = dict(layer=l, expert=e, embedding=E, expert_ff=F, layout_record=' '.join(row),
                              section_relative_offset=rel, bytes=size, type_ids=[gt, ut, dt], rates_n=[ng, ng, nd],
                              bpw=[ng / 16, ng / 16, nd / 16], windows=[wg, wg, wd], trellis_bytes=[G, G, D])
            rel += size
        need(layer_max == maximum and max_types == (lgu, ld), 'layout layer maxima mismatch')
    avg = total_n / (layers * experts * 3 * 16)
    need(rel == experts_size and abs(avg - float(stq['avg_bpw'])) <= 0.000051 and
         windows == set(map(int, window.split('+'))), 'layout aggregate does not match metadata')
    sample.update(layout_avg_bpw=avg, stq_metadata_source=source, codebook=stq['codebook'],
                  pack_declared_codebook_digest=stq.get('codebook_digest'), pack_declared_router_order=stq.get('router_order'))
    return sample


def validate_blob(path, sample, decode):
    import numpy as np
    if decode:
        import stq
        book, _, nlo, rows, digest = stq.table('pair1-w16-v1')
        need(digest == stq.digest_of(book, nlo, rows) == 'c089b4eb', 'local codebook digest mismatch')
    raw = path.read_bytes()
    need(len(raw) == sample['bytes'] and sha(raw) == sample['sha256'], 'sample changed after range read')
    E, F = sample['embedding'], sample['expert_ff']
    at, vec = 0, sum(sample['trellis_bytes'])
    checks = []
    for label, K, M, n, window, size in zip(('gate', 'up', 'down'), (E, E, F), (F, F, E),
                                            sample['rates_n'], sample['windows'], sample['trellis_bytes']):
        pm = np.frombuffer(raw, '<u2', count=size // 2, offset=at).reshape(M // 32, K // 16, 2, n)
        suh = np.frombuffer(raw, '<f2', count=K, offset=vec)
        svh = np.frombuffer(raw, '<f2', count=M, offset=vec + 2 * K)
        need(np.isfinite(suh).all() and np.isfinite(svh).all(), f'{label}: nonfinite scale')
        at += size
        vec += 2 * (K + M)
        check = {'matrix': label, 'shape_input_output': [K, M], 'scales_finite': True}
        if decode:
            need(K * M <= 16_777_216, 'CPU reference memory guard')
            w = stq.weight(stq.pair_major_to_pack(pm, K // 16, M // 16, n), suh, svh, n, window=window)
            need(w.shape == (K, M) and np.isfinite(w).all(), f'{label}: bad reference decode')
            check.update(float64_le_sha256=sha(memoryview(w.astype('<f8', copy=False).tobytes())), decoded_finite=True,
                         min=float(w.min()), max=float(w.max()), l2=math.sqrt(float(np.einsum('ij,ij->', w, w))))
            del w
        checks.append(check)
    need(at == sum(sample['trellis_bytes']) and vec == len(raw), 'trailing or missing blob bytes')
    return checks


def acquire(fetch, m, decode):
    source, first_name = catalog(fetch)
    files, revision = source['files'], source['revision']
    first = None
    headers = {}
    ranges = []

    def get_range(name, part_name, start, size, dest, total=None):
        path = PurePosixPath(part_name)
        need(not path.is_absolute() and '..' not in path.parts and part_name in files, 'part path not in pinned catalog')
        url = f'{HUB}/{REPO}/resolve/{revision}/{quote(part_name, safe="/")}'
        file_bytes, digest = fetch.get(url, name, dest, start=start, size=size, total=total)
        ranges.append(dict(purpose=name, url=url, offset=start, bytes=size, file_bytes=file_bytes, sha256=digest))
        return file_bytes, digest

    def header(part):
        if part not in headers:
            name = first_name if part == 0 else m.part_path(first_name, part)
            buf = io.BytesIO()
            total, _ = get_range(f'header part {part + 1}', name, 0, m.HEADER_BYTES, buf,
                                 first[2][part] if part else None)
            data = buf.getvalue()
            atomic(OUT / f'header-{part + 1:02d}.bin', data)
            parsed = parse_header(m, data, total, part, first)
            headers[part] = (name, parsed)
        return headers[part]

    _, first = header(0)
    version, pid, sizes, table = first

    def section(name, artifact):
        pt, off, size, digest = table[name]
        part_name, _ = header(pt)
        path = OUT / artifact
        if path.exists() and path.stat().st_size == size <= CAP:
            data = path.read_bytes()
            if sha(data) == digest.hex():
                ranges.append(dict(purpose=name, part=part_name, offset=off, bytes=size, file_bytes=sizes[pt],
                                   sha256=digest.hex(), cached=True))
                return data
        dest = io.BytesIO()
        _, actual = get_range(name, part_name, off, size, dest, sizes[pt])
        need(actual == digest.hex(), f'{name} section SHA-256 mismatch')
        data = dest.getvalue()
        atomic(path, data)
        return data

    meta = json.loads(section('meta', 'meta.json'))
    layout = section('experts.layout', 'experts.layout')
    pt, base, span, section_sha = table['experts']
    sample = sample_spec(meta, layout, span)
    name, _ = header(pt)
    temp = OUT / 'expert-L000-E000.bin.partial'
    final = temp.with_suffix('')
    offset = base + sample['section_relative_offset']
    try:
        with temp.open('wb') as out:
            _, checksum = get_range('one routed expert', name, offset, sample['bytes'], out, sizes[pt])
            out.flush()
            os.fsync(out.fileno())
        sample.update(sha256=checksum, part=name, part_index_zero_based=pt, part_offset=offset,
                      experts_section_offset=base, experts_section_bytes=span,
                      experts_section_declared_sha256=section_sha.hex(), experts_section_hash_verified=False)
        # Blob structure and finite scale checks precede publication. Optional
        # reference decode failures are recorded, not allowed to trigger re-fetch.
        sample['matrix_checks'] = validate_blob(temp, sample, False)
        sample['cpu_decode'] = 'skipped'
        if decode:
            try:
                sample['matrix_checks'] = validate_blob(temp, sample, True)
                sample['cpu_decode'] = 'passed'
                sample['checked_local_codebook_digest'] = 'c089b4eb'
            except (ImportError, MemoryError, ValueError, RuntimeError) as err:
                sample['cpu_decode'] = f'{type(err).__name__}: {err}'
        sample.update(repo=REPO, revision=revision, basalt_revision=BASALT_REV, pack_version=version,
                      multipart_pack_id=pid.hex() if len(sizes) > 1 else None, ranges=ranges,
                      charged_https_bytes=fetch.ledger.state['charged'], cap_https_bytes=CAP)
        temp.replace(final)
        sync_dir(OUT)
        save_json(OUT / 'sample.json', sample)
        print(json.dumps(sample, indent=2))
    finally:
        temp.unlink(missing_ok=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--fetch', action='store_true', help='start the approved network attempt')
    cli.add_argument('--no-decode', action='store_true', help='skip dense reference; still validate blob scales')
    args = cli.parse_args()
    if not args.fetch:
        cli.error('explicit --fetch required; this is a network operation')
    if OUT.resolve() != OUT:
        cli.error('refusing a symlinked output directory')
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / 'budget.lock').open('ab') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            need(not (OUT / 'expert-L000-E000.bin').exists() and not (OUT / 'sample.json').exists(), 'one sample already present; refusing network')
            model_file = load_tools(not args.no_decode)
            ledger = Ledger(OUT / 'budget.json')
            need(not any(r['range'] is not None and r['status'] in (200, 416) for r in ledger.state['requests']),
                 'an earlier pack response ignored/refused Range; refusing network')
            acquire(Fetcher(ledger), model_file, not args.no_decode)
        except (OSError, ValueError, KeyError, ImportError, http.client.HTTPException, subprocess.CalledProcessError) as err:
            print(f'Blocked: {type(err).__name__}: {err}', file=sys.stderr)
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
