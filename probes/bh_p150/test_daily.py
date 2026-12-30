"""Offline Phase 8b guard tests: synthetic journals/identity/memory and private dummy files."""
import io
import json
import subprocess as sp
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import p150_service as service
import p150_native as legacy_native  # Historical geometry fixtures only.
from p150_stq import DUAL, SOLO, ALIAS
import install_p150 as install

NEW = '54321000-0000-4000-8888-0123456789ab'


class DailyTests(unittest.TestCase):
    def scan(self, boot, *events):
        buf = b'\n'.join(json.dumps({'_BOOT_ID': boot.replace('-', ''), '__REALTIME_TIMESTAMP': ts,
                                   'MESSAGE': msg}).encode() for ts, msg in events)
        with patch.object(service, 'read', return_value=boot), patch.object(service.sp, 'run', return_value=sp.CompletedProcess([], 0, buf, b'')) as run:
            service.journal()
            cmd = run.call_args.args[0]
            self.assertIn('-b', cmd)
            self.assertIn('-k', cmd)
            if boot == service.HISTORICAL_BOOT:
                self.assertEqual(cmd[-2:], ['--since', '@1798249990'])
            else:
                self.assertNotIn('--since', cmd)

    def test_new_boot(self):
        self.scan(NEW, ('1', 'tenstorrent: ready'), ('2', 'pcieport: bridge enabled'))
        for msg in ('AER: Corrected error', 'NVRM: Xid (PCI:1)', 'IO_PAGE_FAULT', 'oom-kill: task',
                    'IOMMU reported fault', 'AMD-Vi: Event', 'DMAR: fault', 'thunderbolt 0-3: device disconnected'):
            with self.subTest(msg=msg), self.assertRaisesRegex(RuntimeError, 'kernel fault'):
                self.scan(NEW, ('123', msg))

    def test_iommu_default_is_not_a_fault(self):
        self.scan(NEW, ('1', 'iommu: Default domain type: Translated'),
                  ('2', 'DMAR: default domain configured'))
        for msg in ('iommu: translation FAULT at address 0x1234',
                    'DMAR: [DMA Read] fault reason 0x05', 'AMD-Vi: IO_PAGE_FAULT'):
            with self.subTest(msg=msg), self.assertRaisesRegex(RuntimeError, 'kernel fault'):
                self.scan(NEW, ('3', msg))

    def test_only_exact_operator_history(self):
        old = service.HISTORICAL_BOOT
        self.scan(old, *service.HISTORY, ('100', 'tenstorrent: link OK'))
        for timestamp, msg in service.HISTORY:
            for boot, events in ((NEW, [(timestamp, msg)]), (old, [(timestamp, msg)] * 2),
                                 (old, [('999', msg)]), (old, [(timestamp, msg + ' changed')])):
                with self.assertRaisesRegex(RuntimeError, 'kernel fault'):
                    self.scan(boot, *events)
        with self.assertRaisesRegex(RuntimeError, 'journal'):
            self.scan(NEW)

    def test_card_reordered(self):
        b = service.binding
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ('sys', 'dev', 'char'):
                (root/name).mkdir()
            for idx, sn in enumerate((b.B, b.A)):
                card = root/'sys'/f'tenstorrent!{idx}'
                card.mkdir()
                (card/'tt_serial').write_text(sn)
                (card/'tt_card_type').write_text('p150a')
                (card/'device').mkdir()
                (card/'dev').write_text(f'508:{idx}')
                (root/'char'/f'508:{idx}').symlink_to(card)
            def mock_node(node):
                return SimpleNamespace(st_mode=0o020600, st_rdev=service.os.makedev(508, int(node.name)), st_ino=42)
            with patch.multiple(b, SYS=root/'sys', DEV=root/'dev', CHAR=root/'char'), patch.object(Path, 'lstat', mock_node):
                original = service.select_cards(DUAL)
                self.assertEqual([x.node.name for x in original], ['1','0'])
                self.assertEqual(original, b.resolve((b.A,b.B)))
                self.assertEqual(service.select_cards(SOLO), ())
                for ids in [(), (b.A,b.A), ('unknown',)]:
                    with self.assertRaises(RuntimeError):b.resolve(ids)
                for name, val in [('dev','508:0'), ('tt_card_type','other'), ('tt_serial',b.B)]:
                    prev=(card/name).read_text()
                    (card/name).write_text(val)
                    with self.assertRaises(RuntimeError):service.select_cards(DUAL)
                    (card/name).write_text(prev)
                other=root/'sys/tenstorrent!0/tt_serial'
                other.write_text(b.A)
                with self.assertRaisesRegex(RuntimeError, 'duplicate'):service.select_cards(DUAL)
                (card/'tt_serial').write_text(b.B)
                self.assertEqual(service.select_cards(DUAL)[0].node, root/'dev/0')
                with self.assertRaisesRegex(RuntimeError, 'changed'):b.verify(original)

    def test_idle_limits(self):
        for mode in (SOLO, DUAL):
            self.assertEqual(service.memory_limits(mode), (80, 82))
        with patch.object(service.stripe, 'storage_health') as storage, patch.object(service, 'card_health') as card, patch.object(service, 'journal'), patch.object(service, 'check_aer'), \
             patch.object(service.psutil, 'virtual_memory', return_value=SimpleNamespace(available=80 * service.GIB)) as vm, \
             patch.object(service.shutil, 'disk_usage', return_value=SimpleNamespace(free=60 * service.GIB)), \
             patch.object(service, 'command', side_effect=[service.GPU+', 00000000:03:00.0, 31000, 44.2', '']):
            service.health(SOLO, pre=True)
            storage.assert_not_called()
            vm.return_value.available -= 1
            with self.assertRaisesRegex(RuntimeError, '80 GiB'):
                service.health('stq225-stock', pre=True)
            card.assert_not_called()

    def test_aliases(self):
        for mode in (SOLO, DUAL):
            self.assertEqual(service.model_alias(mode), ALIAS)

    def test_retired_profiles(self):
        for mode in ('speed','ram','ram2','ram2-lite','hybrid2','speed2','mxfp4-stock','mxfp4-dual','iq2','iq2-stock','iq2-dual'):
            for fn in (service.artifacts, service.select_cards, service.model_alias, service.memory_limits):
                with self.subTest(mode=mode,fn=fn), self.assertRaisesRegex(RuntimeError, 'inactive mode'):fn(mode)
            with self.assertRaises(RuntimeError):service.bank_path(mode)
            with patch.object(service.os,'umask'), patch.object(service,'asr_status') as status, \
                 patch.object(sys,'argv',['serve_p150.sh','--mode',mode]), redirect_stderr(io.StringIO()), \
                 self.assertRaises(SystemExit) as err:
                service.main()
            self.assertEqual(err.exception.code,2)
            status.assert_not_called()
        with tempfile.TemporaryDirectory() as folder, patch.object(service, 'DEST', Path(folder)), \
                patch.object(service.stq, 'ACTIVE', Path(folder)/'stq225-active.json'):
            root = Path(folder)
            for name in ('hybrid','native','iq1'):
                (root/f'{name}-active.json').touch()
            self.assertEqual(service.active_modes(), ())
            service.stq.ACTIVE.touch()
            self.assertEqual(service.active_modes(), (DUAL, SOLO))
            self.assertEqual(service.DUAL, {DUAL})
            self.assertEqual(service.bank_path(DUAL), root/'T400/dual_hot')
            with self.assertRaises(RuntimeError):service.bank_path(SOLO)

    def test_uniform_native_placement(self):
        from p150_geometry13 import geometry
        for p,n in [(0,14),(0,16),(1,15),(4,16)]:
            copies=n if not p else 0
            text=f'expert homes of 384 per layer: main card {p}, second card 0, RAM 82, file {302-p}; main card copies {copies}\n'
            text+=(f'BH copies13 base={n} slots={n}\n' if not p else f'VRAM expert tier {n} of 384 experts per layer ({p} beside the prompt workspaces)\n')
            text+=f'VRAM expert tier seed: {(n-p)*40} of {(n-p)*40} copy slots filled from the 82 experts a layer held in RAM\n'
            text+='BH loaded width=75 bytes=59719680000\nBH writer slot=0 stripes=100 ok\nBH writer slot=1 stripes=100 ok\n'
            for i in range(40):
                text+=f'BH parity L={i} slot={i%2} first={75*(i//2)} count=75\nBH homes L={i} primary={p} ram=82 file={227-p} card=75 RAM_ranks={p}:54,130:{156+p}\n'
            self.assertEqual(geometry(text,legacy_native.DUAL),(p,n,82))
            aligned=text.replace(':54,130:',':16,92:')
            self.assertEqual(geometry(aligned,legacy_native.DUAL,hot_start=17),(p,n,82))
            with self.assertRaises(RuntimeError):geometry(aligned,legacy_native.DUAL)
            with self.assertRaises(RuntimeError):geometry(text,legacy_native.DUAL,hot_start=17)
            for before,after in [('130:', '129:'),('main card copies '+str(copies),'main card copies 17'),('L=39','L=38'),('seed:', 'bad:'),('slot=1 stripes','slot=0 stripes')]:
                with self.assertRaises(RuntimeError):geometry(text.replace(before,after,1),legacy_native.DUAL)

    def test_native_guards(self):
        mx=legacy_native
        solo=('expert homes of 384 per layer: main card 5, second card 0, RAM 83, file 296; main card copies 0\n'
              'VRAM expert tier 17 of 384 experts per layer (5 beside the prompt workspaces)\n'
              'VRAM expert tier seed: 480 of 480 copy slots filled from the 83 experts a layer held in RAM\n')
        dual=solo+'BH loaded width=75 bytes=59719680000\nBH writer slot=0 stripes=100 ok\nBH writer slot=1 stripes=100 ok\n'
        for i in range(40):
            dual+=f'BH parity L={i} slot={i%2} first={75*(i//2)} count=75\nBH homes L={i} primary=5 ram=83 file=221 card=75 RAM_ranks=5:54,130:162\n'
        self.assertEqual(mx.geometry(solo,mx.SOLO), (5,17,83))
        self.assertEqual(mx.geometry(dual,mx.DUAL), (5,17,83))
        with self.assertRaises(RuntimeError):mx.geometry(dual,mx.SOLO)
        for before,after in [('130:162','129:161'),('L=39','L=38'),('tier 17','tier 56'),('slot=1 stripes','slot=0 stripes')]:
            with self.assertRaises(RuntimeError):mx.geometry(dual.replace(before,after,1),mx.DUAL)

    def test_dual_admission(self):
        vm=SimpleNamespace(available=80*service.GIB)
        with patch.object(service.stripe,'storage_health') as storage, patch.object(service,'select_cards',return_value=('A','B')), patch.object(service,'card_health') as card, \
             patch.object(service,'journal'), patch.object(service,'check_aer'), patch.object(service.psutil,'virtual_memory',return_value=vm), \
             patch.object(service.shutil,'disk_usage',return_value=SimpleNamespace(free=60*service.GIB)), \
             patch.object(service,'command',side_effect=[service.GPU+', 00000000:03:00.0, 31000, 44.2','']):
            service.health(DUAL,pre=True)
            storage.assert_called_once_with(service.check_aer)
            self.assertEqual(card.call_count,2)
            vm.available-=1
            with self.assertRaisesRegex(RuntimeError,'80 GiB'):
                service.health(DUAL,pre=True)

    def test_key_and_port(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'key'
            p.write_text('test-only\n');p.chmod(0o600)
            self.assertEqual(service.persistent_key(p), 'test-only')
            link = p.with_name('link');link.symlink_to(p)
            for f in (link, p.parent):
                with self.assertRaises(RuntimeError):service.persistent_key(f)
            p.chmod(0o640)
            with self.assertRaises(RuntimeError):service.persistent_key(p)
            p.chmod(0o600);p.write_text('  \n')
            with self.assertRaises(RuntimeError):service.persistent_key(p)
        for port in (0, -1, 65536):
            with self.assertRaises(RuntimeError):service.check_port(port)

    def test_fast_commit_and_rollback(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            stage = root / 'staging'
            stage.mkdir()
            targets = {mode: root / mode / 'bin/basalt' for mode in install.FAST_PINS}
            for path in targets.values():
                path.parent.mkdir(parents=True)
                path.write_bytes(b'old')
            def prepare():
                for mode in targets:
                    (stage / mode).write_bytes(mode.encode())
                    (stage / ('old-' + mode)).write_bytes(b'old')
            prepare()
            pins = {mode: install.sha(stage / mode) for mode in targets}
            marker = root / 'fast-pins.json'
            with patch.multiple(install, DEST=root, FAST_PINS=pins):
                (stage / 'iq2-dual').write_bytes(b'bad')
                with self.assertRaisesRegex(RuntimeError, 'publish drift'):
                    install.publish_fast(stage, targets)
                self.assertFalse(marker.exists())
                self.assertTrue(all(path.read_bytes() == b'old' for path in targets.values()))
                (stage / 'commit').unlink()
                prepare()
                install.publish_fast(stage, targets)
                self.assertEqual(marker.read_bytes(), install.FAST_COMMIT)
                self.assertEqual({k: install.sha(v) for k,v in targets.items()}, pins)
                with self.assertRaisesRegex(RuntimeError, 'already committed'):
                    install.publish_fast(stage, targets)

    def test_inactive_asr(self):
        out = io.StringIO()
        with patch.object(service.sp, 'run', return_value=sp.CompletedProcess([], 3, 'inactive\n')), redirect_stdout(out):
            service.asr_status()
        self.assertIn('inactive', out.getvalue())


if __name__ == '__main__':unittest.main()
