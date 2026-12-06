import copy
import json
import pathlib
import struct
import tempfile
import unittest
import workflow as w


def fixture():
    stages={}
    for s in ('a','b','validation'):
        stages[s]={v:{b:{'gain_pct':g,'ci95':[g-.2,g+.2]} for b in ('pgo','old','original')}
                   for v,g in [('pgo',0),('old',4),('tail',.1)]}
    scope=dict(eligible=False,tier='extended',safe_input=True)
    frozen=w.decide(stages,scope)
    report=dict(stages=stages,scope=scope,frozen=frozen)
    report['evaluation']=w.evaluate({'matrix':stages},{'matrix':frozen})['matrix']
    return report


class WorkflowTests(unittest.TestCase):
    def test_outside_structure_is_allowed_but_no_threshold_is_relaxed(self):
        report=fixture()
        self.assertEqual(report['frozen']['v12_policy'],'pgo')
        self.assertEqual(report['frozen']['new_policy'],'old')
        report['stages']['b']['old']['pgo']['ci95'][0]=1.
        self.assertEqual(w.decide(report['stages'],report['scope'])['new_policy'],'pgo')

    def test_third_batch_never_reselects(self):
        report=fixture();report['stages']['validation']['tail']['pgo']['gain_pct']=99.
        self.assertEqual(w.validate_report(report)['new_policy'],'old')

    def test_failed_validation_cannot_be_cached(self):
        report=fixture();report['stages']['validation']['old']['pgo']['ci95'][0]=-1.
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)/'cache.json'
            with self.assertRaises(ValueError):w.write_cache(path,{'binary':'one'},report)
            self.assertFalse(path.exists())

    def test_cache_changes_and_corruption(self):
        identity=dict(binary='one',profile='two',machine={'microcode':'three'},policy='four',matrix='five')
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)/'cache.json';w.write_cache(path,identity,fixture())
            self.assertIsNotNone(w.read_cache(path,identity)[0])
            for key in identity:
                changed=dict(identity);changed[key]='changed'
                self.assertIsNone(w.read_cache(path,changed)[0],key)
            payload=json.loads(path.read_text());payload['report']['evaluation']['new_policy']='pgo'
            path.write_text(json.dumps(payload))
            self.assertIsNone(w.read_cache(path,identity)[0])

    def test_frozen_choice_tamper_rejected_even_with_new_checksum(self):
        report=fixture();report['frozen']['new_policy']='pgo'
        with self.assertRaises(ValueError):w.validate_report(report)

    def test_data_validation_is_separate_from_performance(self):
        valid=struct.pack('<4Q3Q2I2d',0x3152434454455354,2,2,2,0,1,2,0,1,1.,2.)
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)/'input.csr';path.write_bytes(valid)
            result=w.screen(path);self.assertTrue(result['safe_input']);self.assertEqual(result['tier'],'extended')
            for offset,value in [(32,1),(48,3),(56,2)]:
                raw=bytearray(valid);struct.pack_into('<I',raw,offset,value);path.write_bytes(raw)
                with self.assertRaises(ValueError):w.screen(path)
            for raw in (valid[:-1],valid+b'junk',valid[:-8]+struct.pack('<d',float('nan'))):
                path.write_bytes(raw)
                with self.assertRaises(ValueError):w.screen(path)

if __name__=='__main__':unittest.main()
