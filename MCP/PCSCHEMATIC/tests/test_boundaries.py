import json
from pathlib import Path
import pytest
from pcsbridge.config import Config
from pcsbridge.errors import BridgeError
from pcsbridge.service import Service

@pytest.fixture
def cfg(tmp_path):
    return Config(tmp_path,tmp_path/'runtime')

@pytest.mark.parametrize('name',['../other.pro',r'..\other.pro',r'C:\outside.pro',r'\\server\share\a.pro','inputs/a.pro:stream','/outside.pro'])
def test_escape_refused(cfg,name):
    with pytest.raises(BridgeError):cfg.path(name,must_exist=False)

def test_write_default_refused(cfg):
    with pytest.raises(BridgeError) as e:cfg.path('outputs/new.pro',must_exist=False,write=True)
    assert e.value.code=='READ_ONLY'

def test_windows_powershell_utf8_bom_workspace_marker(tmp_path):
    marker=tmp_path/'.pcs-isolated-workspace.json'
    marker.write_text('{"purpose":"disposable-pcs-workspace"}',encoding='utf-8-sig')
    cfg=Config(tmp_path,tmp_path/'runtime',allow_write=True)
    cfg.writable()
    assert cfg.path('outputs/new.pro',must_exist=False,write=True)==tmp_path/'outputs/new.pro'

def test_hardlink_refused(cfg,tmp_path):
    original=tmp_path/'a.pro';original.write_text('a');link=tmp_path/'b.pro'
    import os
    try:os.link(original,link)
    except OSError as e:
        if getattr(e,'winerror',None)==1:pytest.skip('This volume does not support hardlinks; actual OS link test unavailable.')
        raise
    with pytest.raises(BridgeError):cfg.path('b.pro')

def test_health_without_config_still_available(monkeypatch):
    monkeypatch.delenv('PCSCHEMATIC_MCP_WORKSPACE',raising=False)
    r=Service().call('health')
    assert r['ok'] and r['result']['transport_ready'] and not r['result']['native_session']

def test_stale_source_rejected(tmp_path):
    p=tmp_path/'x.pro';p.write_text('.PCsCADProject x V17.0\n.PageNo 1\n')
    config=tmp_path/'config.json';config.write_text(json.dumps({'workspace':str(tmp_path)}))
    r=Service(config).call('page',filename='x.pro',sha256='old',page=1)
    assert r['error']['code']=='STALE_SOURCE'
