"""Host-only release and fail-closed tests. Never start the engine or canary."""
import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import p150_service as svc
import p150_stripe as stripe
import p150_stq as stq


class StripeTests(unittest.TestCase):
    def test_descriptor_pair(self):
        paths={str(stq.PACK),str(stripe.DATA)}
        stripe.descriptors(paths)
        for item in paths:
            with self.assertRaisesRegex(RuntimeError,'descriptor'):
                stripe.descriptors(paths-{item})

    def test_wrong_seal_and_decision(self):
        for key in ('SEAL_SHA','BASELINE','APPROVAL','LONG','AUDIT'):
            with self.subTest(key=key), patch.object(stripe,key,'bad'):
                with self.assertRaisesRegex(RuntimeError,'release drift'):
                    svc.artifacts(stq.DUAL,262144)

    def test_wrong_filesystem(self):
        with self.assertRaisesRegex(RuntimeError,'stripe filesystem'):
            stripe.watch({stq.PACK:stripe.stamp(stq.PACK)},svc.RESOURCE_FS)

    def test_source_identity(self):
        bad=stripe.stamp(stq.PACK);bad[1]+=1
        with self.assertRaisesRegex(RuntimeError,'stripe identity'):
            stripe.watch({stq.PACK:bad},svc.HOME_FS)

    def test_stripe_dependency_is_dual_only(self):
        with patch.object(stripe,'watch',side_effect=RuntimeError('missing stripe')):
            with self.assertRaisesRegex(RuntimeError,'missing stripe'):
                svc.artifacts(stq.DUAL)
            for mode in svc.active_modes():
                if mode!=stq.DUAL:svc.artifacts(mode)[2]()

    def test_thermal_trip_and_missing_sensor(self):
        class Temp:
            def __init__(self,value):self.value=value
            def read_text(self):return str(self.value)
        for values in ([],[0],[56000,80000]):
            with patch.object(Path,'glob',return_value=[Temp(v) for v in values]):
                with self.assertRaisesRegex(RuntimeError,'NVMe thermal guard'):
                    stripe.storage_health(lambda p:None)
        with patch.object(Path,'glob',return_value=[Temp(79999)]):
            checked=[];stripe.storage_health(checked.append);self.assertEqual(len(set(checked)),2)

if __name__=='__main__':unittest.main()
