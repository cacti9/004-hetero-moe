"""T334 exact collector in synthetic single-process tests; no engine or device."""
import sys,time,tempfile,subprocess as sp,unittest,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import ista_cache_guard as c


class Terminal(unittest.TestCase):
    def run_case(self,child,abstime=3,observe=None):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'raw'; p.touch(mode=0o600)
            with p.open('rb') as f:
                def cutoff():
                    s=os.fstat(f.fileno())
                    if not os.path.samestat(s,p.lstat()) or s.st_nlink!=1 or s.st_size>16: raise RuntimeError('inode')
                    return s.st_size==16
                src='import os,sys,time,signal\nf=open("raw","wb",buffering=0)\n'+child
                start=time.monotonic()
                with sp.Popen([sys.executable,'-IB','-c',src],stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,cwd=t) as proc:
                    try:
                        return c.p.collect(proc,start+abstime,observe or (lambda p:None),terminal=cutoff)
                    finally:
                        if proc.poll() is None:proc.kill();proc.wait(timeout=2)

    def test_exit(self):
        self.assertEqual(self.run_case('f.write(bytes(16));print(7);print(9,file=sys.stderr)'),(b'7\n',b'9\n'))
        self.assertEqual(self.run_case('time.sleep(.65);f.write(bytes(16))'),(b'',b''))

    def test_reject(self):
        for code in ['f.write(bytes(15))','f.write(bytes(17))','f.write(bytes(16));sys.exit(8)',
                     'f.write(bytes(16));os.kill(os.getpid(),signal.SIGTERM)',
                     'f.write(bytes(16));time.sleep(.2);f.truncate(8)',
                     'f.write(bytes(16));os.unlink("raw");open("raw","wb").write(bytes(16))',
                     'f.write(bytes(16));print("x"*2000)', 'f.write(bytes(16));time.sleep(1.5)',
                     'f.write(bytes(16));os.close(1);os.close(2);time.sleep(1.5)']:
            with self.subTest(child=code):
                with self.assertRaises(RuntimeError): self.run_case(code)
        with self.assertRaises(RuntimeError):self.run_case('f.write(bytes(16));time.sleep(.35)',.15)
        def lost(_):raise FileNotFoundError('observer error')
        with self.assertRaises(FileNotFoundError): self.run_case('time.sleep(.8);f.write(bytes(16))',observe=lost)

    def test_bracket(self):
        def check(cut,end):c.drain(dict(last_watch_ns=2,cut_ns=cut,previous=c.CAP,watch_done_ns=cut,phase='exit-first'),1,end)
        check(100,200)
        for cut,end in [(1,300),(2,800000000),(2300000000,2400000000),(400,300)]:
            with self.assertRaises(RuntimeError):check(cut,end)

if __name__=='__main__':unittest.main()
