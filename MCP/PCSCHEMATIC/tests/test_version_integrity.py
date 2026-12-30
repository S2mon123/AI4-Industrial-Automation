import copy,hashlib,json
from pathlib import Path
from unittest.mock import patch
import pytest
from pcsbridge.errors import BridgeError
from pcsbridge.runtime_identity import RuntimeIdentity
from pcsbridge.config import Config
from pcsbridge.installation import check,MARKER
from pcsbridge.plans import validate

def test_live_source_replacement_refused():
    with patch('pcsbridge.runtime_identity.capture',return_value={'source_sha256':'old','files':{}}):identity=RuntimeIdentity()
    with patch('pcsbridge.runtime_identity.capture',return_value={'source_sha256':'new','files':{}}):
        with pytest.raises(BridgeError) as error:identity.check()
    assert error.value.code=='RUNTIME_SOURCE_CHANGED'

def test_launch_copy_ownership_binds_binary_and_library(tmp_path):
    root=tmp_path/'private';root.mkdir();exe=root/'PCsELcad.exe';exe.write_bytes(b'unchanged')
    tlb=root/'PCsELcad.tlb';tlb.write_bytes(b'types')
    evidence={'sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'typelib':str(tlb)}
    record={'schema':'pcs-private-installation-1','purpose':'task-owned-vendor-copy','source_executable':str(tmp_path/'original/PCsELcad.exe'),
            'executable_sha256':evidence['sha256'],'typelib_sha256':hashlib.sha256(tlb.read_bytes()).hexdigest()}
    (root/MARKER).write_text(json.dumps(record));cfg=Config(tmp_path,tmp_path,executable=exe)
    cache=root/'CACHE/SYMBOLS';cache.mkdir(parents=True)
    (root/'PCSCAD.INI').write_text('[Settings]\nCacheDirectory=%SYSDIR%CACHE\\SYMBOLS\\\n','utf8')
    assert check(cfg,evidence)['executable_unchanged']
    shared=tmp_path/'shared-cache';shared.mkdir()
    (root/'PCSCAD.INI').write_text('[Settings]\nCacheDirectory='+str(shared)+'\n','utf8')
    with pytest.raises(BridgeError) as error:check(cfg,evidence)
    assert error.value.code=='PRIVATE_CACHE_REQUIRED'
    (root/'PCSCAD.INI').write_text('[Settings]\nCacheDirectory=%SYSDIR%CACHE\\SYMBOLS\\\n','utf8')
    tlb.write_bytes(b'changed')
    with pytest.raises(BridgeError) as error:check(cfg,evidence)
    assert error.value.code=='PRIVATE_INSTALLATION_CHANGED'

def test_free_catalog_metadata_cannot_be_added_to_graphics(tmp_path):
    (tmp_path/'a.sym').write_text('symbol')
    p={'title':'case','pages':[{'number':'1','title':'case','symbols':[{'id':'a','file':'a.sym','name':'-K1','x_mm':0,'y_mm':0,'type':'fabricated'}]}]}
    with pytest.raises(BridgeError) as error:validate(p,Config(tmp_path,tmp_path))
    assert error.value.code=='CATALOG_BINDING_REQUIRED'

def test_catalog_binding_checked_against_all_associated_symbols(tmp_path):
    symbol=tmp_path/'a.sym';symbol.write_bytes(b'actual');h=hashlib.sha256(symbol.read_bytes()).hexdigest()
    binding={'article':'123','symbol_index':0,'database_sha256':'db','record_sha256':'record','symbol_inventory':[{'index':0,'mapping':'RESOLVED','file':str(symbol),'sha256':h},{'index':1,'mapping':'UNRESOLVED','definition':'other'}]}
    actual={'binding':binding,'provenance':{'article_field':'ART','type_field':'TYPE','snapshot':str(tmp_path/'db.mdb'),'source_sha256':'db'},
            'record':{'ART':'123','TYPE':'real'},'pin_names':['A1','A2'],'symbol_sha256':h,'symbol_count':2,'symbol_index':0}
    class Database:
        def component(self,*args):return actual
    p={'title':'case','pages':[{'number':'1','title':'case','symbols':[{'id':'a','file':'a.sym','name':'-K1','x_mm':0,'y_mm':0,
        'type':'real','article':'123','pin_names':['A1','A2'],'component_binding':copy.deepcopy(binding)}]}]}
    v=validate(p,Config(tmp_path,tmp_path),Database());assert v['component_coverage'][0]['status']=='PARTIAL'
    p['pages'][0]['symbols'][0]['component_binding']['symbol_inventory'][1]['definition']='tampered'
    with pytest.raises(BridgeError) as error:validate(p,Config(tmp_path,tmp_path),Database())
    assert error.value.code=='CATALOG_BINDING_MISMATCH'
