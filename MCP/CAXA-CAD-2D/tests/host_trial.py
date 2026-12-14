"""Explicit opt-in desktop integration on a fresh synthetic project."""
import sys,os,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from jobs import *
if sys.argv[1:]!=['--run-local-caxa']:raise SystemExit('requires --run-local-caxa')
root=Path(tempfile.mkdtemp(prefix='CAXA 现场验证 '))
os.environ['CAXA_MCP_WORKSPACE']=str(root)
print(root,flush=True)
def test(**args):
    p=plan(**args)
    r=run_job(folder(p['job_id']),p,**args)
    print(r,flush=True)
    assert r['status'] in ['VERIFIED','REVIEW_REQUIRED','READBACK']
    return r
spec=DrawingSpec(title='符号测试',sheets=[dict(id='S',entities=[dict(type='rectangle',id='B',points=[[50,70],[160,130]]),dict(type='circle',id='H',points=[[70,100]],radius=6),dict(type='text',id='T',points=[[105,100]],text='K1',alignment='MIDDLE_CENTER',width_factor=.8,rotation=30)])])
r=test(spec=spec)
h=inventory(r['job_id'],kind='CIRCLE')['rows'][0]['handle']
r2=test(parent=r['job_id'],changes=[Change(action='radius',handle=h,number=9)])
assert inventory(r2['job_id'],kind='CIRCLE')['rows'][0]['radius']==9
source_file=folder(r2['job_id'])/'drawing.exb'
(root/'回读.exb').write_bytes(source_file.read_bytes())
r3=test(filename='回读.exb')
assert sha(source_file.read_bytes())==sha((root/'回读.exb').read_bytes())
assert abs(inventory(r3['job_id'],kind='CIRCLE')['rows'][0]['radius']-9)<1e-6
print('PASS')
