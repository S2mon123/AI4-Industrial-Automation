import json
from pathlib import Path
from unittest.mock import patch
import pytest
from pcsbridge.config import Config
from pcsbridge.database import ComponentDatabase
from pcsbridge.errors import BridgeError
from pcsbridge.service import Service

def test_query_validates_bounds_before_reader(tmp_path):
    db=ComponentDatabase(Config(tmp_path,tmp_path))
    db.prepare=lambda:(tmp_path/'snapshot.mdb',{'table':'Components'})
    for args in ({'limit':101,'match':'exact','value':'x'},{'limit':1,'match':'sql','value':'x'},{'limit':1,'match':'exact','value':''}):
        with pytest.raises(BridgeError):db.call('search',**args)

def test_missing_or_ambiguous_article_is_not_selected(tmp_path):
    db=ComponentDatabase(Config(tmp_path,tmp_path))
    db.prepare=lambda:(tmp_path/'snapshot.mdb',{'table':'Components','article_field':'EANNUMBER'})
    db.search=lambda *a,**kw:{'rows':[],'has_more':False}
    with pytest.raises(BridgeError) as error:db.component('unknown')
    assert error.value.code=='COMPONENT_NOT_UNIQUE'

def test_staging_requires_explicit_workspace_write(tmp_path):
    cfg=tmp_path/'config.json';cfg.write_text(json.dumps({'workspace':str(tmp_path),'allow_write':False}))
    s=Service(cfg)
    result=s.call('stage_component',article='any',name='-K1',x_mm=0,y_mm=0,job_id='a')
    assert result['error']['code']=='READ_ONLY' and s.database is None and s.native is None

def test_catalog_fields_have_explicit_size_limits(tmp_path):
    from pcsbridge.plans import validate
    sym=tmp_path/'a.sym';sym.write_text('test')
    plan={'title':'case','pages':[{'title':'case','number':'1','symbols':[{'id':'one','file':'a.sym','name':'-K1','x_mm':0,'y_mm':0,'pin_names':[None]}]}]}
    with pytest.raises(BridgeError):validate(plan,Config(tmp_path,tmp_path))
