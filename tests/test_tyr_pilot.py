"""Bounded pilot authorization tests: no media, model or rendering calls."""
import hashlib,json,sys,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tyr_pilot import validate
import tyr_pilot
from compliance import production_blockers

class PilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.run=self.root/'work/runs/pilot'
        for d in ('input','plans','polished'):(self.run/d).mkdir(parents=True)
        self.source=self.run/'input/source.mp4';self.source.write_bytes(b'test source')
        self.plans={s:self.run/'plans'/f'pilot-{s}.json' for s in ('01','02')}
        for p in self.plans.values():p.write_text(json.dumps({'source':'work/runs/pilot/input/source.mp4','source_sha256':hashlib.sha256(b'test source').hexdigest(),'segments':[[0,16]],'opening_reviewed':True}))
        self.cfg={'id':'tyr-gameplay','status':'ACTIVE','production_allowed':True,'automatic_publishing':False,'automatic_submission':False,'pilot':{'production_route':'tyr_bounded_pilot','run':'work/runs/pilot','max_outputs':2,'authorized':True,'human_approval_required':True,'unrestricted_production':False,'plan_sha256':{s:hashlib.sha256(p.read_bytes()).hexdigest() for s,p in self.plans.items()}}}
        self.cp=self.root/'campaigns/tyr-gameplay/config/campaign.json';self.cp.parent.mkdir(parents=True)
        self.cp.with_name('clips.json').write_text('[]');self.save()
    def save(self):self.cp.write_text(json.dumps(self.cfg))
    def check(self):validate(self.root,self.cfg,self.run,self.plans)
    def test_authorized_two(self):self.check()
    def test_general_path_blocked(self):self.assertTrue(production_blockers('tyr-gameplay',self.root))
    def test_disabled(self):
        self.cfg['production_allowed']=False;self.save()
        with self.assertRaises(ValueError):self.check()
    def test_third_slot(self):
        self.plans['03']=self.plans['01']
        with self.assertRaises(ValueError):self.check()
    def test_changed_plan(self):
        self.plans['01'].write_text('{}')
        with self.assertRaises(ValueError):self.check()
    def test_changed_source(self):
        self.source.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.check()
    def test_wrong_run(self):
        with self.assertRaises(ValueError):validate(self.root,self.cfg,self.root/'outside',self.plans)
    def test_extra_output(self):
        (self.run/'polished/third.mp4').write_bytes(b'output')
        with self.assertRaises(ValueError):self.check()
    def test_other_run_output(self):
        other=self.root/'work/runs/old';(other/'polished').mkdir(parents=True)
        (other/'run.json').write_text('{"campaign":"tyr-gameplay"}');(other/'polished/old.mp4').write_bytes(b'x')
        with self.assertRaises(ValueError):self.check()
    def test_publish_enabled(self):
        self.cfg['automatic_publishing']=True;self.save()
        with self.assertRaises(ValueError):self.check()
    def test_unrelated_campaign_not_bypassed(self):
        self.assertTrue(production_blockers('listable-distributed',self.root,production_route='tyr_bounded_pilot'))
    def test_overlap(self):
        p=self.plans['01'];a=json.loads(p.read_text());a['segments']=[[0,10],[5,15]];p.write_text(json.dumps(a));self.cfg['pilot']['plan_sha256']['01']=hashlib.sha256(p.read_bytes()).hexdigest();self.save()
        with self.assertRaises(ValueError):self.check()
    def invoke(self):
        with patch.object(tyr_pilot,'__file__',str(self.root/'app/tyr_pilot.py')):
            tyr_pilot.main()
    def test_two_outputs_retry_and_shutdown(self):
        def fake(root,run,slot,plan):
            p=run/'polished'/f'tyr-pilot-{slot}.mp4';p.write_bytes(('synthetic '+slot).encode());return p
        with patch.object(tyr_pilot,'render',side_effect=fake) as render:
            self.invoke();self.assertEqual(render.call_count,2)
            saved=json.loads(self.cp.read_text());self.assertFalse(saved['production_allowed']);self.assertEqual(saved['pilot']['finished_outputs'],2)
            saved['production_allowed']=True;self.cp.write_text(json.dumps(saved));self.invoke()
            self.assertEqual(render.call_count,2)
        self.assertEqual(len(list((self.run/'polished').glob('*.mp4'))),2)
    def test_failure_closes_gate_keeps_slot(self):
        with patch.object(tyr_pilot,'render',side_effect=RuntimeError('synthetic failure')):
            with self.assertRaises(RuntimeError):self.invoke()
        self.assertFalse(json.loads(self.cp.read_text())['production_allowed'])
        self.assertEqual(json.loads((self.run/'pilot-ledger.json').read_text())['01']['state'],'reserved')
        self.assertFalse((self.run/'pilot.lock').exists())
    def test_other_heavy_job_not_interrupted(self):
        lock=self.root/'cache/HEAVY-LOCK';lock.parent.mkdir();lock.write_text('other job')
        with self.assertRaises(FileExistsError):self.invoke()
        self.assertEqual(lock.read_text(),'other job');self.assertFalse(json.loads(self.cp.read_text())['production_allowed'])

if __name__=='__main__':unittest.main()
