"""Offline two-question T191 codec. No engine, external libraries or executable pack data."""
from pathlib import Path
import fcntl
import hashlib
import json
import os
import re
import struct
import types
import unicodedata

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / '.scratch'
T003 = LAB / 'T003/basalt'
OUT = LAB / 'T199'
PACK = LAB / 'T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
WHOLE = '8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae'
HEADER = '07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a'
REHASH = '47aaa9dddc33c6a6390222a638d590ed71212264dce28b8f6085016704a7ac71'
PINS = {
    'tokenizer': (T003/'tools/tokenizer.py', 'a4aac7fa2b5cb0cc253bc80f7b9a7e14b7b6598dc5afe9ec7a5bba8eb88451b5'),
    'encoder': (T003/'serve/models/deepseek41_encoding.py', 'ce451b9d8b06e5b19d5caa6d7e8302ddb64695c0da008d52d4ad82fc36fba14b'),
    'pilot': (ROOT/'probes/ista_quality_pilot/pilot.py', '6ab5ab42ebfd1614939a0f53e487003ea4af55f88ef3661634629462383cb346'),
}
FILES = ('chat_template.jinja', 'merges.txt', 'token_type.json', 'tokenizer.json', 'vocab.json')
FROZEN = 'aedfcba363a11a8c891bf63b5160b04a31b0917b979f2ac03c3fcce1e347945e'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pinned(path, digest):
    data = path.read_bytes()
    check(sha(data) == digest, 'source drift: '+path.name)
    return data


def sections():
    # Trust only the independently pinned archived header, not live offsets.
    head = pinned(LAB/'T049/header', HEADER)
    receipt = json.loads(pinned(LAB/'T189/receipt.json', REHASH))
    check(receipt['status']=='pass' and receipt['sha256']==WHOLE, 'whole-file receipt')
    stats = receipt['fd_before']
    check(all(receipt[k]==stats for k in ('path_before','path_after','fd_after')), 'prior continuity')
    _, _, count, size = struct.unpack_from('<8sIIQ', head)
    check(size == stats['size'] == receipt['bytes_read'], 'size')
    index = {}
    for i in range(count):
        name, start, n, digest, part = struct.unpack_from('<64sQQ32sB', head, 64+128*i)
        if not name.startswith(b'tokenizer/'):
            continue
        key = name[10:].rstrip(b'\0').decode('ascii')
        check(key not in index and not part and 0 < n <= 3_000_000 and len(head)<=start<=size-n, 'index')
        index[key] = (start, n, digest.hex())
    check(tuple(sorted(index))==FILES, 'tokenizer section set')
    data = {}
    with open(PACK.parent/'download.lock', 'rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        fd = os.open(PACK, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            def unchanged():
                for s in (os.fstat(fd), PACK.lstat()):
                    check(all(getattr(s, 'st_'+k)==v for k,v in stats.items()), 'pack continuity')
            unchanged()
            for key, (start, n, digest) in index.items():
                raw = os.pread(fd, n, start)
                check(len(raw)==n and sha(raw)==digest, 'section: '+key)
                if key != 'chat_template.jinja':  # data only; never run pack code
                    data[key] = raw
            unchanged()
        finally:
            os.close(fd)
    return data, index


class RestrictedRegex:
    """Project JoyAI Unicode properties onto ASCII only, after control matching."""
    escape = staticmethod(re.escape)

    @staticmethod
    def compile(pattern):
        if r'\p{' not in pattern:
            return re.compile(pattern)  # literal controls and the CJK range are unchanged
        for prop in 'NLPSM':
            chars = ''.join(chr(i) for i in range(128) if unicodedata.category(chr(i))[0]==prop)
            if prop == 'N':  # first pattern uses a standalone property
                chars = '['+chars+']'
            else:
                chars = re.escape(chars)
            pattern = pattern.replace(r'\p{'+prop+'}', chars)
        return re.compile(pattern)


def local(name):
    # Only allowlisted, SHA-checked source bytes execute, never pyc or a pack script.
    path, digest = PINS[name]
    data = pinned(path, digest)
    mod = types.ModuleType(name)
    if name == 'tokenizer':
        check(data.count(b'\nimport regex\n')==1, 'regex import')
        data = data.replace(b'\nimport regex\n', b'\n# ASCII projection\n')
        mod.regex = RestrictedRegex
    exec(compile(data, str(path), 'exec'), mod.__dict__)
    return mod


# Independent segmentation oracle for these two literal ASCII user spans only.
PIECES = (
    ('Reply',' with',' digits',' only',':',' what',' is',' ','38',' plus',' ','47','?'),
    ('Reply',' with',' one',' uppercase',' word',' only',':',' which',' is',' a',' fruit',',',' PEAR',' or',' DESK','?'),
)


def oracle(pieces, vocab, merges):
    ranks = {tuple(m.split(' ')):i for i,m in enumerate(merges)}
    ids = []
    for piece in pieces:
        check(piece.isascii() and piece.isprintable(), 'oracle domain')
        symbols = list(piece.replace(' ', 'Ġ'))
        while True:
            candidates = [(ranks[p], i) for i,p in enumerate(zip(symbols, symbols[1:])) if p in ranks]
            if not candidates:
                break
            _, j = min(candidates)
            symbols[j:j+2] = [symbols[j]+symbols[j+1]]
        ids.extend(vocab[s] for s in symbols)
    return ids


class Codec:
    eos = 1
    vocab = 129280

    def __init__(self):
        files, index = sections()
        t, enc, pilot = (local(k) for k in ('tokenizer','encoder','pilot'))
        self.pilot = pilot
        cfg = json.loads(files['tokenizer.json'])
        types_ = json.loads(files['token_type.json'])
        vocab = json.loads(files['vocab.json'])
        merges = files['merges.txt'].decode().replace('\r\n','\n').split('\n')
        check(len(vocab)==len(types_)==self.vocab==cfg['vocab_size'] and
              set(vocab.values())==set(range(self.vocab)), 'vocabulary')
        check(cfg['model']=='gpt2' and cfg['pre']=='joyai-llm' and not cfg['add_bos_token'] and
              cfg['pre_patterns']==t.JOYAI_PATTERNS and len(merges)==cfg['n_merges']==127741, 'tokenizer config')
        tok = t.Tokenizer(sorted(vocab, key=vocab.get), merges, types_, pre=cfg['pre'])
        special = cfg['special_ids']
        check(special['tokenizer.ggml.eos_token_id']==self.eos==vocab[enc.eos_token] and
              special['tokenizer.ggml.bos_token_id']==0==vocab[enc.bos_token] and
              special['tokenizer.ggml.padding_token_id']==self.eos and
              tok.encode(enc.eos_token, parse_special=True)==[self.eos], 'EOS')
        controls = [enc.bos_token,enc.USER_SP_TOKEN,enc.ASSISTANT_SP_TOKEN,enc.thinking_end_token]
        markers = [vocab[s] for s in controls]
        check(all(types_[i] in (3,4) for i in markers+[self.eos]), 'control types')
        self._encoded = {}
        for (question, _), pieces in zip(pilot.TASKS, PIECES, strict=True):
            check(''.join(pieces)==question and tok._split(question)==list(pieces), 'segmentation')
            text = enc.encode_messages([dict(role='user', content=question)], thinking_mode='chat', drop_thinking=True)
            check(text==pilot.chat(question), 'render')
            ids = tok.encode(text, parse_special=True)
            expected = markers[:2]+oracle(pieces, vocab, merges)+markers[2:]
            check(ids==expected and tok.decode(ids, errors='strict')==text and self.eos not in ids and
                  len(ids)<=pilot.MAX_PROMPT, 'prompt round trip or oracle')
            self._encoded[text] = tuple(ids)
        self._tok = tok
        self.prompts = tuple(self._encoded.values())
        self.freeze = dict(version='t199-v1', t049=HEADER, t189=REHASH, sections=index,
                           sources={k:v[1] for k,v in PINS.items()}, eos=self.eos, vocab=self.vocab,
                           prompts=self.prompts, controls=markers, max_new=pilot.CAP)
        self.payload = (json.dumps(self.freeze, sort_keys=True, separators=(',',':'))+'\n').encode()
        self.identity = sha(self.payload)
        check(self.identity == FROZEN, 'frozen prompt drift')

    def encode(self, text):
        check(text in self._encoded, 'not a pilot question')
        return self._encoded[text]

    def decode_visible(self, ids):
        # Called after the pilot has checked and removed exactly one terminal EOS.
        check(0<len(ids)<self.pilot.CAP and all(type(i) is int and 0<=i<self.vocab and
              self._tok.token_types[i]==1 for i in ids), 'not plain tokens')
        text = self._tok.decode(ids, errors='strict')
        check(text.strip() and '\ufffd' not in text and '｜' not in text and
              all(ch in '\t\r\n' or unicodedata.category(ch) not in ('Cc','Cf') for ch in text) and
              not any(token in text for token in self._tok.special_tokens) and
              not re.search(r'(?i)<\s*/?\s*think\b', text), 'not visible')
        return text


if __name__ == '__main__':
    os.umask(0o077)
    c = Codec()
    OUT.mkdir(mode=0o700, exist_ok=True)
    path = OUT/'freeze.json'
    if path.exists():
        check(pinned(path, c.identity)==c.payload, 'private payload')
    else:
        with path.open('xb') as f:
            f.write(c.payload)
    print('identity', c.identity, 'lengths', tuple(map(len,c.prompts)), 'EOS', c.eos)
