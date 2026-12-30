"""The public CLI must preserve paths outside the inherited Windows codepage."""
import json,os,subprocess,sys
from pathlib import Path

def test_json_output_remains_utf8_under_gbk(tmp_path):
    root=Path(__file__).resolve().parents[1];workspace=tmp_path/'中文空间';workspace.mkdir()
    cfg=tmp_path/'config.json';cfg.write_text(json.dumps({'workspace':str(workspace),'runtime':str(tmp_path/'runtime')},ensure_ascii=False),'utf8')
    request=tmp_path/'args.json';request.write_text(json.dumps({'filename':'不存在📄.pro'},ensure_ascii=False),'utf8')
    proc=subprocess.run([sys.executable,'-B',str(root/'cli.py'),'--config',str(cfg),'project','--args-file',str(request)],cwd=root,capture_output=True,env={**os.environ,'PYTHONIOENCODING':'gbk'},timeout=30)
    assert proc.returncode==2,proc.stderr
    data=json.loads(proc.stdout.decode('utf8'))
    assert data['error']['code']=='NOT_FOUND'
    assert '不存在📄.pro' in data['error']['details']['path']
