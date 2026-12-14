import sys,os,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import jobs
from server import caxa_example,DrawingSpec
if sys.argv[1:]!=['--run-local-caxa']:raise SystemExit('requires --run-local-caxa')
root=Path(tempfile.mkdtemp(prefix='CAXA panel '))
os.environ['CAXA_MCP_WORKSPACE']=str(root)
def host(**args):
    p=jobs.plan(**args)
    r=jobs.run_job(jobs.folder(p['job_id']),p,**args)
    print(r,flush=True)
    assert r['status'] in ('VERIFIED','REVIEW_REQUIRED')
    return r['job_id']
job=host(spec=DrawingSpec(**caxa_example('panel')))
refs=jobs.inventory(job,kind='INSERT')
print(refs['rows'],flush=True)
assert refs['matched']==4
k=refs['rows'][0]
result=host(parent=job,changes=[jobs.Change(handle=k['handle'],action='attribute',tag='TAG',value='K11')])
assert any(['TAG','K11'] in [list(a) for a in row['attributes']] for row in jobs.inventory(result,kind='INSERT')['rows'])
print('PASS')
