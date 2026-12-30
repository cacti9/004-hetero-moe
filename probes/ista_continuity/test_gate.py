"""No real inputs. Synthetic read-only descriptors, bytes, matrices and receipts."""
import os
import struct
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import gate as g
import numpy as np


class Gate(unittest.TestCase):
    def setUp(self):
        self.writer = os.memfd_create('synthetic', os.MFD_CLOEXEC)
        self.addCleanup(os.close, self.writer)
        os.write(self.writer, b'0123456789')
        self.fd = os.open(f'/proc/self/fd/{self.writer}',os.O_RDONLY)
        self.addCleanup(os.close, self.fd)

    def test_exact_spans(self):
        with self.assertRaises(g.Reject):
            g.Once(self.writer,10,[(0,10)])
        for spans in [[(-1,3)],[(0,0)],[(1,5),(5,2)],[(9,2)],[(3,1),(3,1)]]:
            with self.assertRaises(g.Reject):
                g.Once(self.fd,10,spans)
        reader = g.Once(self.fd,10,[(7,3),(0,2)])
        with self.assertRaises(g.Reject): reader.read(0,2)
        self.assertEqual(reader.read(7,3),b'789')
        with self.assertRaises(g.Reject): reader.read(7,3)
        with self.assertRaises(g.Reject): reader.finish()
        self.assertEqual(reader.read(0,2),b'01')
        self.assertEqual(reader.finish(),5)
        self.assertEqual(os.lseek(self.fd,0,os.SEEK_CUR),0)

    def test_mutation_and_short_read(self):
        reader = g.Once(self.fd,10,[(0,10)])
        os.ftruncate(self.writer,9)
        with self.assertRaises(g.Reject): reader.read(0,10)
        self.assertEqual(reader.used,10)
        with self.assertRaises(g.Reject): reader.read(0,10)
        with self.assertRaises(g.Reject): reader.finish()
        with self.assertRaises(g.Reject): g.Once(self.fd,10,[])

    def test_substitution(self):
        reader = g.Once(self.fd,10,[(0,10)])
        reader.read(0,10)
        fd = os.memfd_create('other')
        self.addCleanup(os.close, fd)
        os.write(fd,b'0123456789')
        dup = os.open(f'/proc/self/fd/{fd}', os.O_RDONLY)
        self.addCleanup(os.close, dup)
        os.dup2(dup,self.fd)
        with self.assertRaises(g.Reject): reader.finish()

    def test_decoders(self):
        grid = np.ones((2048,8),'i1')
        raw = struct.pack('<e',2.)+bytes(32)+struct.pack('<8H',0,0x9000,*([0]*6))
        a = g.iq(raw,grid,1,256)
        self.assertEqual(a.shape,(256,1))
        self.assertTrue(np.all(a[:32]==2.25) and np.all(a[32:64]==5.25))
        b = g.fp4(bytes([0x81,0xF7]*8),bytes([128]),1,32)
        self.assertEqual(b[:4,0].tolist(), [1.,0.,12.,-12.])
        self.assertTrue(np.signbit(b[1,0]))
        with self.assertRaises(g.Reject): g.fp4(bytes(16),bytes([255]),1,32)
        f = np.array([[1.,.125,.0625,-.0625]*4],'f4')
        y = g.mse(f)
        self.assertTrue(np.array_equal(y, np.array([[.875,.125,0.,0.]*4],'f4')))
        self.assertFalse(np.signbit(y[0,3]))

    def test_matrix_and_receipt(self):
        w = np.array([[1.,2.],[0.,-0.]],'f4')
        hashes = [g.matrix_digest(w+i,(2,2)) for i in range(3)]
        key = (0,1)
        ctx = bytes(32)
        arm = struct.pack('<i',1)
        coord = struct.pack('<ii',*key)
        triple = g.sha(arm+ctx+coord+b''.join(hashes))
        record = arm+bytes(32)+coord+triple
        g.verify_triple(record,ctx,0,key,hashes)
        for values in [hashes[::-1], hashes[:-1], [g.sha(w.T.copy())]+hashes[1:]]:
            with self.assertRaises(g.Reject): g.verify_triple(record,ctx,0,key,values)
        with self.assertRaises(g.Reject): g.verify_triple(record,b'x'*32,0,key,hashes)
        with self.assertRaises(g.Reject): g.verify_triple(record,ctx,0,(0,2),hashes)
        with self.assertRaises(g.Reject): g.matrix_digest(w.T,(2,2))
        with self.assertRaises(g.Reject): g.matrix_digest(w,(1,4))
        w[0,0] = np.nan
        with self.assertRaises(g.Reject): g.matrix_digest(w,(2,2))
        with self.assertRaises(g.Reject): g.checked(b'bad',g.sha(b'good').hex())

    def test_manifest(self):
        # Synthetic pins scoped to this unit test; production does not accept user pins.
        ctx = b'x'*32
        def rec(arm,first=0):
            a = struct.pack('<i',arm)
            entries = b''.join(struct.pack('<ii',l,1)+b'd'*32 for l in [first,1,2])
            return a+g.sha(a+ctx+entries)+entries
        wire = ctx+rec(1)+rec(2)+rec(3)
        with patch.object(g,'PIN',g.sha(wire).hex()):
            self.assertEqual(len(g.parse(wire)[2]),3)
            with self.assertRaises(g.Reject): g.parse(wire[:-1]+b'z')
        for bad in (ctx+rec(1)+rec(2,1)+rec(3),ctx+rec(1)+rec(3)+rec(2),b'y'+wire[1:]):
            with patch.object(g,'PIN',g.sha(bad).hex()):
                with self.assertRaises(g.Reject): g.parse(bad)


if __name__ == '__main__':
    unittest.main()
