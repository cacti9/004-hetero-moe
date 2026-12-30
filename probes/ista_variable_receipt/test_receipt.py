import unittest
from receipt import parse, SIZES, VARIABLE

def mock(mode='uniform', victim='stock'):
    caps=VARIABLE if mode=='variable' else ({'uniform':204,'low198':198,'low189':189}[mode],)*40
    banner=f'auto flags: resident {sum(a*b for a,b in zip(caps,SIZES))/1e9:.1f} GB, pool-workers 15\n'.encode()
    lines=['basalt deepseek41: VRAM expert tier 9.19 GiB, 33 of 384 experts per layer (9%); CPU pool 15 workers', 'basalt deepseek41: VRAM expert tier 57 of 384 experts per layer (33 beside the prompt workspaces)']
    for i,(cap,size) in enumerate(zip(caps,SIZES)):
        raw=(cap+1)*size; capacity=(raw+2097151)//2097152*2097152
        lines.append(f'LAB302 layer={i} primary=33 copy=24 ram={cap} spare={cap} file={351-cap} raw={raw} capacity={capacity} registered={capacity} vmm=1')
    lines += [f'LAB313 mode={mode} victim={victim} evicted=10 changed={0 if victim=="stock" else 3} retained=950', 'LAB310 settled visits=16600 active=100 submitted_ready_blobs=100 logical_bytes=691200000 route=0123456789abcdef', 'basalt deepseek41: TIER final: 99600 lookups: 40.0% VRAM, 0.0% second card, 0.0% bus copy, 60.0% CPU (file 0.1%); promoted 0, dropped 0, bus 50%/50%', 'basalt deepseek41: TIER final: 100 experts read into the RAM tier (unbuffered)', 'LAB310 cli_return=0']
    return banner, ('\n'.join(lines)+'\n').encode()

class TestReceipt(unittest.TestCase):
    def test_valid(self):
        for mode in ('uniform','variable'):
            for victim in ('stock','duplicate'):
                b,s=mock(mode,victim); self.assertEqual(parse(b,s,mode,victim)['blobs'],100)
    def test_bad(self):
        b,s=mock()
        variants=[s.replace(b'layer=1 ',b'layer=0 '),s.replace(b'primary=33 copy=24',b'primary=32 copy=24',1),s.replace(b'vmm=1',b'vmm=2',1),s.replace(b'visits=16600',b'visits=16599'),s.replace(b'lookups: 40.0%',b'lookups: 41.0%'),s.replace(b'100 experts read',b'101 experts read'),s.replace(b'changed=0',b'changed=1'),s+b'LAB310 cli_return=0\n',s+b'warning: bad\n',s+b'basalt deepseek41: expert homes of 384 per layer\n',s.replace(b'LAB313 mode=',b'xLAB313 mode='),s.replace(b'LAB310 cli_return=0\n',b'')]
        for bad in variants:
            with self.subTest(bad=bad[-100:]):
                with self.assertRaises(ValueError): parse(b,bad,'uniform','stock')
        with self.assertRaises(ValueError): parse(b[:-1],s,'uniform','stock')
        with self.assertRaises(ValueError): parse(b,s,'variable','stock')
if __name__=='__main__': unittest.main()
