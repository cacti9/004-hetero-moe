"""Local child pipes only; do not run any engine or hardware checks."""
from pathlib import Path
import subprocess as sp
import sys
import time
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from ista_pilot_guard import collect


class Pipes(unittest.TestCase):
    def child(self,program,limit=5):
        with sp.Popen([sys.executable,'-IBS','-c','import os; '+program],stdout=sp.PIPE,stderr=sp.PIPE) as p:
            try:
                return collect(p,time.monotonic()+limit,lambda proc:None)
            finally:
                if p.poll() is None:
                    p.kill(); p.wait(timeout=2)

    def test_duplex(self):
        self.assertEqual(self.child('os.write(2,b"d"*100000);os.write(1,b"v"*1024)'),(b'v'*1024,b'd'*100000))

    def test_limits(self):
        for program in ('os.write(1,b"a"*1025)','os.write(2,b"d"*1048577)','os._exit(1)'):
            with self.assertRaises(RuntimeError): self.child(program)

    def test_deadline(self):
        with self.assertRaisesRegex(RuntimeError,'deadline'):
            self.child('os.close(1);os.close(2);exec("while True: pass")',.15)


if __name__=='__main__': unittest.main()
