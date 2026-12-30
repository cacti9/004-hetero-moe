"""Prepare T112 embedded inputs and trace from pinned T111 synthetic files only."""
from hashlib import sha256
from pathlib import Path
import json
import struct as st

lab = Path(__file__).resolve().parents[2]
root = lab/'.scratch/T111/verified'
out = lab/'.scratch/T112'


def prepare():
    pin = '1a3098f5d4f5086edfe15161fb9931c83aa905fb5f6e89720a1677061067ee4a'
    data = (root/'manifest.json').read_bytes()
    assert sha256(data).hexdigest() == pin
    files = json.loads(data)['files']
    assert len(files)==15
    blobs = {}
    for name,rec in files.items():
        blob = (root/name).read_bytes()
        assert len(blob)==rec['bytes'] and sha256(blob).hexdigest()==rec['sha256']
        blobs[name] = blob
    print('T111 manifest + all 15 synthetic blobs verified',pin,flush=True)
    meta = blobs['direct.meta']
    coef = bytearray(4096)
    for g in range(16):
        for n in range(32):
            start = 192*(g//8)
            d, = st.unpack_from('<e',meta,start+2*n)
            h = (meta[start+64+16*(g%8)+n//2] >> (4*(n%2))) & 15
            i = 512*(g//8) + 256*(n//16) + 32*(g%8) + n%16
            st.pack_into('<f',coef,4*i,d*(1+2*(h&7)))
            st.pack_into('<f',coef,4*(i+16),-.125 if h&8 else .125)
    header = ['// Generated only from T111 synthetic fixtures.\n']
    for rows in (1,8):
        sums = bytearray(4096)
        x = bytearray(blobs['x.bf16'])
        trace = bytearray(blobs['prefix.f32'][7*1024:9*1024]+bytes(1024)+blobs['expected.f32'])
        y = bytearray(blobs['expected.bf16'])
        for r in range(8):
            for g in range(16):
                total = 0
                for n in range(32):
                    t = 128*(n//16)+16*r+n%16
                    i = 2*(256*g+t)
                    if r>=rows:
                        st.pack_into('<H',x,i,0)
                    total += st.unpack('<f',b'\0\0'+x[i:i+2])[0]
                    if g==15:
                        dot, = st.unpack_from('<i',blobs['p.i32'],4*(g*256+r*32+n))
                        st.pack_into('<f',trace,2048+4*t,dot)
                        if r>=rows:
                            for page in range(4):
                                st.pack_into('<f',trace,page*1024+4*t,0)
                            st.pack_into('<H',y,2*t,0)
                assert total == (st.unpack_from('<i',blobs['r.i32'],4*(g*8+r))[0] if r<rows else 0)
                for j in range(8):
                    idx = 512*(g//8)+256*(g%2)+64*((g%8)//2)+16*(r%4)+2*j+r//4
                    st.pack_into('<f',sums,4*idx,total)
        header.append('const Fixture r%d{\n'%rows)
        side = coef[:2048]+sums[:2048]+coef[2048:]+sums[2048:]
        for name,buf in [('x',x),('v',blobs['direct.bfp2']),('side',side),('trace',trace),('y',y)]:
            print(rows,name,len(buf),sha256(buf).hexdigest(),flush=True)
            words = st.unpack('<%dI'%(len(buf)//4),buf)
            header.append('{'+','.join('0x%08xu'%v for v in words)+'},\n')
        header.append('};\n')
    (out/'vectors.hpp').write_text(''.join(header))
