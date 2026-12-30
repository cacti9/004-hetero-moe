import math
import struct
import unittest
import zlib

import validate as v


def fixture():
    row = [0, *range(6), *([0.25] * 6), 1.0, *([0.0] * 5119)]
    body = b''.join(v.RECORD.pack(p, *row[1:]) for p in range(v.COUNT))
    return v.HEADER.pack(v.MAGIC, 3, v.COUNT, v.RECORD.size, zlib.adler32(body)) + body + v.TRAILER


def rechecksum(data):
    b = bytearray(data)
    struct.pack_into('<I', b, 20, zlib.adler32(b[v.HEADER.size:-len(v.TRAILER)]))
    return bytes(b)


class ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.good = fixture()

    def bad(self, data):
        with self.assertRaises(ValueError):
            v.validate(data, 3)

    def changed(self, offset, fmt, value):
        b = bytearray(self.good)
        struct.pack_into(fmt, b, offset, value)
        return rechecksum(b)

    def test_good(self):
        self.assertEqual(v.RECORD.size, 20532)
        self.assertEqual(v.validate(self.good, 3), 3)
        with self.assertRaises(ValueError): v.validate(self.good, 4)

    def test_framing(self):
        self.bad(self.good[:-1]); self.bad(self.good + b'x')
        b = bytearray(self.good); b[-1] ^= 1; self.bad(b)
        b = bytearray(self.good); b[v.HEADER.size + 100] ^= 1; self.bad(b)
        b = bytearray(self.good); b[0] ^= 1; self.bad(b)
        b = bytearray(self.good); struct.pack_into('<I', b, 8, 8); self.bad(b)
        b = bytearray(self.good); struct.pack_into('<I', b, 12, 127); self.bad(b)
        b = bytearray(self.good); struct.pack_into('<I', b, 16, 1); self.bad(b)

    def test_rows(self):
        base = v.HEADER.size
        for off, fmt, value in [(0, '<I', 1), (4, '<i', 384), (8, '<i', 0),
                                 (28, '<f', 0.0), (28, '<f', math.nan),
                                 (28, '<f', 0.5), (52, '<f', math.inf),
                                 (52, '<f', 0.0)]:
            with self.subTest(offset=off, value=value):
                self.bad(self.changed(base + off, fmt, value))
        self.bad(self.changed(base + 127*v.RECORD.size, '<I', 126))


if __name__ == '__main__': unittest.main()
