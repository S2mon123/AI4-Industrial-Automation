import hashlib,json
from pathlib import Path
from unittest.mock import patch
import pytest
from pcsbridge.config import Config
from pcsbridge.errors import BridgeError
from pcsbridge.jobs import Jobs,lock

@pytest.fixture
def jobs(tmp_path):
    runtime=tmp_path/'runtime';runtime.mkdir()
    (tmp_path/'.pcs-isolated-workspace.json').write_text('{"purpose":"disposable-pcs-workspace"}')
    return Jobs(Config(tmp_path,runtime,allow_write=True))

def test_cross_operation_replay_is_refused(jobs):
    a=jobs.run('one','build',{'x':1},lambda ctx:{'file':'new'})
    assert a['state']=='PASS'
    with pytest.raises(BridgeError) as e:jobs.run('one','edit',{'x':1},lambda ctx:pytest.fail('Must not execute'))
    assert e.value.code=='JOB_CONFLICT'

def test_full_inputs_bind_identity_and_same_input_does_not_replay(jobs):
    original=jobs.run('one','build',{'a':1,'b':2},lambda ctx:{'status':'PASS'})
    assert jobs.run('one','build',{'b':2,'a':1},lambda ctx:pytest.fail('Must not replay'))==original
    with pytest.raises(BridgeError):jobs.run('one','build',{'a':1,'b':3},lambda ctx:None)

def test_existing_empty_output_is_preserved(jobs):
    directory=jobs.cfg.workspace/'outputs/preexisting';directory.mkdir(parents=True)
    with pytest.raises(BridgeError) as e:jobs.run('preexisting','build',{},lambda ctx:None)
    assert e.value.code=='EXISTS' and directory.is_dir()

def test_io_exception_leaves_failed_receipt(jobs):
    def action(ctx):raise OSError('simulated volume I/O failure')
    assert jobs.run('failure','stage',{},action)['state']=='FAIL'
    assert jobs.get('failure')['state']=='FAIL'

def test_unexpected_error_after_native_call_is_unknown(jobs):
    def action(ctx):ctx.native_started=True;raise RuntimeError('result processing interrupted')
    assert jobs.run('failure','build',{},action)['state']=='UNKNOWN'

def test_partial_child_is_not_promoted(jobs):
    assert jobs.run('partial','export',{},lambda ctx:{'tables':[{'status':'PARTIAL'}]})['state']=='PARTIAL'

def test_source_snapshot_and_second_digest_check(jobs):
    source=jobs.cfg.workspace/'source.pro';source.write_bytes(b'original')
    expected=hashlib.sha256(source.read_bytes()).hexdigest()
    def action(ctx):
        source.write_bytes(b'changed after snapshot')
        assert ctx.sources['project'].read_bytes()==b'original'
        return {'status':'PASS'}
    result=jobs.run('source','clone',{},action,{'project':(source,expected)})
    assert result['state']=='FAIL' and not result['source_postcheck']['unchanged']

def test_source_change_during_copy_is_refused(jobs):
    source=jobs.cfg.workspace/'source.pro';source.write_bytes(b'original')
    expected=hashlib.sha256(source.read_bytes()).hexdigest()
    from pcsbridge import jobs as module
    copy=module.shutil.copy2
    def change(a,b):
        copy(a,b);source.write_bytes(b'changed')
    with patch.object(module.shutil,'copy2',side_effect=change):
        r=jobs.run('stale','clone',{},lambda ctx:pytest.fail('Must not execute'),{'project':(source,expected)})
    assert r['state']=='FAIL' and r['error']['code']=='STALE_SOURCE'

def test_abandoned_running_job_becomes_unknown(jobs):
    receipt=jobs.root/'dead.json';receipt.write_text(json.dumps({'schema':'pcs-write-job-1','state':'RUNNING'}))
    assert jobs.get('dead')['state']=='UNKNOWN'

def test_active_job_is_not_mistaken_for_abandoned(jobs):
    receipt=jobs.root/'live.json';receipt.write_text(json.dumps({'schema':'pcs-write-job-1','state':'RUNNING'}))
    with lock(jobs.root/'live.lock'):
        r=jobs.get('live');assert r['state']=='RUNNING' and r['active_writer']
