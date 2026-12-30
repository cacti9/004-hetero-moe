"""T208: fixed teacher-forced diagnostic. No engine, transport, or arbitrary prompts."""
from pathlib import Path
import hashlib
import json
import math
from itertools import permutations, product
import os
import re
import types

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'.scratch/T208'
T199 = 'f2ae092a905152ef6b90a96771b4f2b4bd7f48738af440af3f0f1390ddb811e1'
FROZEN = 'b34c6b793097ba61c9568c193b2d3ee090fd247aa27158870567ba4bdf2e68f3'
VOCAB = 129280
def unique(values):
    answer, = set(values)
    return answer


# Literal keys plus independent executable checks over fixed, public data only.
# Interleaved by family. No evaluation of prompt strings or generated text.
ITEMS = (
    ('math', 'Digits only: 247 + 586?', '833', 247+586),
    ('logic', 'Rae is older than Lou. Kit is older than Rae. Youngest name only?', 'Lou', unique(order[0] for order in permutations(('Kit','Rae','Lou')) if order.index('Kit')>order.index('Rae')>order.index('Lou'))),
    ('code', 'Python 3: print("hammock"[1:6:2]). Output only.', 'amc', 'hammock'[1:6:2]),
    ('math', 'Digits only: 104 times 27?', '2808', 104*27),
    ('logic', 'All wugs are red. No red thing is wet. Can a wug be wet? YES or NO only.', 'NO', 'YES' if any(wug and wet for wug,red,wet in product((0,1),repeat=3) if (not wug or red) and not (red and wet)) else 'NO'),
    ('code', 'Python 3: print(sum(range(3, 16, 3))). Output only.', '45', sum(range(3,16,3))),
    ('math', 'A bag costs 84 cents. Pay 5 dollars. Change in cents, digits only?', '416', 500-84),
    ('logic', 'Badge is in A, B or C. Not B. A is empty. Letter only?', 'C', unique(set('ABC')-set('AB'))),
    ('code', 'Python 3: print("stressed"[::-1]). Output only.', 'desserts', 'stressed'[::-1]),
    ('math', 'Digits only: remainder of 853 divided by 19?', '17', 853%19),
    ('logic', 'Start north. Turn right 90 degrees three times. Direction in uppercase only?', 'WEST', ('NORTH','EAST','SOUTH','WEST')[3%4]),
    ('code', 'Python 3: print(7 // 2, 7 % 2). Output only.', '3 1', f'{7//2} {7%2}'),
    ('math', 'Solve 4*x + 9 = 61. Digits only.', '13', (61-9)//4),
    ('logic', 'Today is Friday. In 10 days it will be what weekday? Name only.', 'Monday', ('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')[(4+10)%7]),
    ('code', 'Python 3: print("/".join(["x", "y", "z"])). Output only.', 'x/y/z', '/'.join(['x','y','z'])),
    ('math', 'A rectangle is 17 by 23. Perimeter, digits only?', '80', 2*(17+23)),
    ('logic', 'Line up P, Q, R. Q precedes P. R precedes Q. Give order as three letters without spaces.', 'RQP', unique(''.join(s) for s in permutations('PQR') if s.index('Q')<s.index('P') and s.index('R')<s.index('Q'))),
    ('code', 'Python 3: print("banana".replace("na", "X", 1)). Output only.', 'baXna', 'banana'.replace('na','X',1)),
)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def blob(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',',':'), allow_nan=False)+'\n').encode('ascii')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def ascii_split(text):
    """Alternate JoyAI segmentation for printable ASCII. Number runs are cut first."""
    require(text.isascii() and text.isprintable() and text==text.strip() and '  ' not in text,'ASCII span')
    punct = r'[!-/:-@\[-`{-~]'
    word = re.compile(punct+r'[A-Za-z]+| ?[A-Za-z]+| ?'+punct+r'+| +')
    result = []
    for part in re.split('([0-9]{1,3})',text):
        result.extend([part] if part.isdigit() else word.findall(part))
    require(''.join(result)==text, 'alternate split')
    return result


def build():
    # Use T199's authenticated section reader and local T003 modules, not
    # Codec.encode (restricted to the prior two questions). No T191 task input.
    path = ROOT/'probes/ista_pilot_codec/codec.py'
    raw = path.read_bytes()
    require(digest(raw)==T199, 'T199 drift')
    c = types.ModuleType('t199')
    c.__file__ = str(path)
    exec(compile(raw, str(path), 'exec'), c.__dict__)
    files, sections = c.sections()
    t, enc = c.local('tokenizer'), c.local('encoder')
    cfg, vocab, tt = (json.loads(files[n]) for n in ('tokenizer.json','vocab.json','token_type.json'))
    merges = files['merges.txt'].decode().replace('\r\n','\n').split('\n')
    require(cfg['pre']=='joyai-llm' and t.JOYAI_PATTERNS==cfg['pre_patterns'] and
            len(vocab)==len(tt)==cfg['vocab_size']==VOCAB and len(merges)==127741 and
            set(vocab.values())==set(range(VOCAB)) and not cfg['add_bos_token'], 'codec')
    tok = t.Tokenizer(sorted(vocab,key=vocab.get), merges, tt, pre=cfg['pre'])
    markers = [enc.bos_token, enc.USER_SP_TOKEN, enc.ASSISTANT_SP_TOKEN, enc.thinking_end_token, enc.eos_token]
    bos, user, assistant, close, eos = [vocab[s] for s in markers]
    require(bos==0 and eos==cfg['special_ids']['tokenizer.ggml.eos_token_id']==1 and
            len(set(markers))==5 and all(tok.encode(s, parse_special=True)==[vocab[s]] and
            tt[vocab[s]] in (3,4) for s in markers), 'boundaries')
    messages, turns, expected, plain, all_pieces = [], [], [bos], [], []
    for number, (family, question, answer, computed) in enumerate(ITEMS, 1):
        require(str(computed)==answer,'key mismatch at turn '+str(number))
        for role, text in [('user',question), ('assistant',answer)]:
            pieces = ascii_split(text)
            require(tok._split(text)==pieces, 'segmentation')
            all_pieces.extend(pieces)
            ids = tok.encode(text, parse_special=True)
            require(ids and all(tt[i]==1 for i in ids) and tok.decode(ids,errors='strict')==text, 'plain span')
            plain.extend(ids)
            messages.append(dict(role=role,content=text))
            if role=='user':
                expected.extend([user,*ids,assistant,close])
            else:
                a = len(expected)
                expected.extend([*ids,eos])
                turns.append(dict(turn=number,family=family,answer_indices=list(range(a,a+len(ids))),eos_index=a+len(ids)))
    require(c.oracle(all_pieces,vocab,merges)==plain,'BPE')
    rendered = enc.encode_messages(messages,thinking_mode='chat',drop_thinking=True)
    ids = tok.encode(rendered,parse_special=True)
    require(ids==expected and tok.decode(ids, errors='strict')==rendered,'full rendering')
    answers = [i for turn in turns for i in turn['answer_indices']]
    ends = [turn['eos_index'] for turn in turns]
    require(15<=len(turns)<=24 and len(ids)<=768 and ids.count(bos)==1 and
            ends==[i for i,v in enumerate(ids) if v==eos] and ids[-1]==eos and
            answers==sorted(set(answers)) and set(answers).isdisjoint(ends), 'coverage')
    return dict(version='t208-v1', vocab=VOCAB, ids=ids, answer_indices=answers, eos_indices=ends,
                turns=turns, eos=eos, t199_sha256=T199, tokenizer_sha256=digest(blob(sections)),
                items_sha256=digest(blob(ITEMS)), alignment='target i uses row i-1',
                primary='mean_answer_nll', secondary='mean_turn_nll', unit='nats')


def score(plan, logits):
    """Consume the complete [N,V] native-float32 row bank; inspect answer predictors only."""
    import numpy as np
    require(type(plan) is dict and digest(blob(plan))==FROZEN, 'not frozen T208 plan')
    require(isinstance(logits,np.ndarray) and logits.dtype==np.float32 and
            logits.shape==(len(plan['ids']),VOCAB), 'logit shape or dtype')
    losses, per_turn = [], []
    for turn in plan['turns']:
        values = []
        for i in turn['answer_indices']:
            row = np.asarray(logits[i-1], dtype=np.float64)
            require(np.isfinite(row).all(), 'nonfinite predictor')
            # Subtract the target from the maximum before adding log(sum),
            # preserving small losses even when every float32 logit is huge.
            maximum = float(row.max())
            gap = maximum-float(row[plan['ids'][i]])
            row -= maximum
            with np.errstate(under='ignore'):
                np.exp(row,out=row)
            values.append(gap+math.log(float(row.sum(dtype=np.float64))))
        losses.extend(values)
        per_turn.append(dict(turn=turn['turn'], family=turn['family'], answer_tokens=len(values),
                             mean_answer_nll=math.fsum(values)/len(values)))
    return dict(plan_sha256=FROZEN, unit='nats', answer_tokens=len(losses),
                mean_answer_nll=math.fsum(losses)/len(losses),
                mean_turn_nll=math.fsum(t['mean_answer_nll'] for t in per_turn)/len(per_turn),
                per_turn=per_turn)


if __name__=='__main__':
    os.umask(0o077)
    obj=build()
    data=blob(obj)
    require(digest(data)==FROZEN, 'frozen plan drift')
    OUT.mkdir(mode=0o700,exist_ok=True)
    path=OUT/'plan.json'
    if path.exists():
        require(path.read_bytes()==data,'existing plan drift')
    else:
        with path.open('xb') as stream:
            stream.write(data)
    print('plan',digest(data),'tokens',len(obj['ids']),'answers',len(obj['answer_indices']),'turns',len(obj['turns']))
