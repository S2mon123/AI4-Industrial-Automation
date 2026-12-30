import hashlib,json
from pathlib import Path
from pcsbridge.service import Service

def test_symbol_change_refused_before_native_launch(tmp_path):
    (tmp_path/'inputs').mkdir();(tmp_path/'plans').mkdir()
    symbol=tmp_path/'inputs/a.sym';symbol.write_text('initial')
    plan={'title':'Case','pages':[{'number':'1','title':'Test','symbols':[{'id':'s','file':'inputs/a.sym','name':'-X1','x_mm':10,'y_mm':20}]}]}
    file=tmp_path/'plans/test.json';file.write_text(json.dumps(plan))
    config=tmp_path/'config.json';config.write_text(json.dumps({'workspace':str(tmp_path),'allow_write':True}))
    (tmp_path/'.pcs-isolated-workspace.json').write_text('{"purpose":"disposable-pcs-workspace"}')
    s=Service(config);reviewed=s.call('validate_plan',filename='plans/test.json')['result']
    symbol.write_text('changed')
    r=s.call('build',filename='plans/test.json',sha256=hashlib.sha256(file.read_bytes()).hexdigest(),source_hashes=reviewed['source_hashes'],job_id='case1')
    assert not r['ok'] and r['error']['code']=='STALE_SOURCE'
    assert s.native is None

def test_reader_does_not_poison_new_response_queue(tmp_path):
    import io,queue
    from pcsbridge.protocol import NativeClient
    from pcsbridge.config import Config
    c=NativeClient(Config(tmp_path,tmp_path));old=queue.Queue();new=queue.Queue();c.responses=new
    c._reader(io.StringIO('{"id":"old"}\n'),old)
    assert new.empty() and old.get()['id']=='old' and old.get() is None
