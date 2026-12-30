"""T420 hybrid2: fixed native GPU primaries, T417 card bank, IQ1_M elsewhere."""
import json,re
from install_p150 import DEST,need,stamp,sha
import p150_native as native
MODE='hybrid2'
ALIAS='deepseek-v4.1-flash-1214-hybrid-mxfp4-iq1_m'
PIN='a5a40a7b59a5e3412c60fb0e1889091228d97476c604681c195902ad9b952856'
SEAL='231a1c5c56decbad57e40a917ec3c2dbe9f478f275049cd535833ab2a88062f0'
AUDITS=['6877ba49cb34293b0ea81116570706f93bdef0cc21072efbc7671bf1c884c19b','4ded8b8199035dc769091b9fdecd9f252b435eb3e52b3f7719c5a0d25baff677']
SPEED=['8d51c9494d3472ab219a426acf31d586bc94d657512962f9eb869a3f4b859735','274ad090e6b35e903f88039f4cbcaf753bf3faff153ca983e4fe0c15b7fa93bc']
ACTIVE=DEST/'hybrid-active.json'
BANK=DEST/'mxfp4_hot'

def commit():
    need(len(SPEED)==2 and all(re.fullmatch('[0-9a-f]{64}',d) for d in SPEED),'hybrid not qualified')
    return (json.dumps(dict(pin=PIN,bank=SEAL,iq='IQ1_M',source=native.RECEIPT,audits=AUDITS,speed=SPEED),sort_keys=True)+'\n').encode()

def watch(watched,files,home_fs):
    seal=DEST/'hybrid-bank.json'
    watched.update({ACTIVE:stamp(ACTIVE),seal:stamp(seal)})
    need(ACTIVE.read_bytes()==commit() and sha(seal)==SEAL,'hybrid receipt')
    watched.update(native.watch_parts(DEST/'native-pack.json',home_fs))
    files.update({'mxfp4_hot/'+k:v for k,v in json.loads(seal.read_bytes())['files'].items()})

def geometry(text):
    need(text.count('HY15 budget main=12 ram=210 ')==1 and 'base=9024307200' in text,'hybrid primary bytes')
    need(text.count('BH loaded width=75 bytes=59719680000 ')==1 and sorted(re.findall(r'BH writer slot=(\d+) stripes=100 ',text))==['0','1'],'hybrid bank')
    need(text.count('BH parity ')==text.count('BH homes ')==40,'hybrid layers')
    for l in range(40):
        need(text.count(f'BH parity L={l} slot={l%2} first={75*(l//2)} count=75\n')==1 and
             text.count(f'BH homes L={l} primary=12 ram=210 file=87 card=75 RAM_ranks=12:16,92:296\n')==1,'hybrid L'+str(l))
    need('expert homes of 384 per layer: main card 12, second card 0, RAM 210, file 162; main card copies 0 ' in text and
         text.count('beside the prompt workspaces')==text.count('VRAM expert tier 32 of 384 experts per layer (12 beside the prompt workspaces)')>0 and
         text.count('VRAM expert tier seed: 800 of 800 copy slots filled from the 210 experts a layer held in RAM')==1,'hybrid placement')
    return 12,32,210
