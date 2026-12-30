"""T106 host IQ1_S factor layout, little endian. No I/O, no SDK imports."""
import hashlib
import numpy as np


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def geometry(k,n):
    require(k > 0 and n > 0 and k%256 == n%32 == 0, 'expected full slabs')
    return k//256, n//32


def ternary_pages(v):
    """[K,N] int8 {-1,0,1} -> bytes of [Kt,Nt,320]."""
    k,n = v.shape
    kb,nt = geometry(k,n)
    require(v.dtype==np.int8 and v.min()>=-1 and v.max()<=1, 'not ternary')
    # Each 4-lane byte = [nz0,neg0,nz1,neg1,...] from bit 0 upward.
    rows = v.reshape(kb*8,2,16,nt,2,16).transpose(0,3,1,4,2,5).reshape(-1,64,16)
    bits = np.stack((rows!=0,rows<0), axis=-1)
    pages = np.empty((len(rows),320),'u1')
    pages[:,:64] = np.any(rows!=0,axis=-1)*127
    pages[:,64:] = np.packbits(bits.reshape(len(rows),2048), axis=1, bitorder='little')
    return pages.tobytes()


def pack(raw,k,n,grid):
    """Original IQ1_S raw [N,K/256,50] -> (BFP2_B bytes, metadata bytes)."""
    kb,nt = geometry(k,n)
    require(len(raw)==n*kb*50, 'IQ length')
    require(grid.shape==(2048,8) and grid.dtype==np.int8, 'grid layout')
    blocks = np.frombuffer(raw,'u1').reshape(n,kb,50)
    d = blocks[:,:,:2].copy().view('<f2').reshape(n,kb)
    require(np.isfinite(d).all(), 'nonfinite IQ scale')
    h = blocks[:,:,34:].copy().view('<u2')
    low = blocks[:,:,2:34].reshape(n,kb,8,4)
    v = np.empty((n,kb,8,4,8),np.int8)
    for j in range(4):
        index = low[...,j].astype('<u2') + 256*((h//(8**j))%8)
        v[:,:,:,j,:] = grid[index]
    meta = np.empty((kb,nt,192),'u1')
    meta[:,:,:64] = d.T.copy().reshape(kb,nt,32).view('u1')
    high = (h>>12).astype('u1').reshape(nt,32,kb,8).transpose(2,0,3,1)
    meta[:,:,64:] = (high[...,::2] | (high[...,1::2]<<4)).reshape(kb,nt,128)
    return ternary_pages(v.reshape(n,k).T),meta.tobytes()


def factors(pages,meta,k,n,hashes=None):
    """Return int8 V[K,N], float32 D[K/256,N], uint8 Htop[K/32,N].

    Structural checks alone cannot catch arbitrary valid substitutions. Pass
    trusted hashes (sha256 of pages, then meta) for integrity of both streams.
    """
    kb,nt = geometry(k,n)
    require(len(pages)==kb*8*nt*320 and len(meta)==kb*nt*192, 'factor length')
    if hashes is not None:
        require((sha(pages),sha(meta))==tuple(hashes), 'digest mismatch')
    data = np.frombuffer(pages,'u1').reshape(-1,320)
    codes = data[:,64:].reshape(-1,64,4)
    exponent = np.any(codes!=0,axis=-1)*127
    require(np.array_equal(data[:,:64],exponent), 'noncanonical exponent')
    lanes = (codes[...,None] >> np.array([0,2,4,6],'u1')) & 3
    require(not np.any(lanes==2), 'invalid code 2')
    rows = np.array([0,1,0,-1],np.int8)[lanes]
    v = rows.reshape(kb*8,nt,2,2,16,16).transpose(0,2,4,1,3,5).reshape(k,n)
    slabs = np.frombuffer(meta,'u1').reshape(kb,nt,192)
    d = slabs[:,:,:64].view('<f2').reshape(kb,n)
    require(np.isfinite(d).all(), 'nonfinite factor scale')
    pairs = slabs[:,:,64:].reshape(kb,nt,8,16)
    high = np.stack((pairs%16,pairs//16),axis=-1).transpose(0,2,1,3,4).reshape(k//32,n)
    return v,d.astype('<f4'),high


def reconstruct(v,d,high):
    """FP32 B[K,N]; integer eighths and a scale per group per column."""
    k,n = v.shape
    odd = 1+2*(high%8)
    shift = np.where(high>=8,-1,1).astype(np.int8)
    scale8 = d.repeat(8,axis=0)*odd*np.float32(0.125)
    eighths = 8*v.reshape(k//32,32,n)+shift[:,None,:]
    return (scale8[:,None,:]*eighths).reshape(k,n)
