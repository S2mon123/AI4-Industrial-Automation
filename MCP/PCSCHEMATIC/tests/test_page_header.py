import pytest
from pcsbridge.config import Config
from pcsbridge.plans import validate
from pcsbridge.errors import BridgeError

def test_header_inputs_and_field_definitions_are_explicit(tmp_path):
    (tmp_path/'header.sym').write_text('.PCsCADSymbol header V17.0\n')
    p={'title':'Header','page_data_definitions':['Drawing no. '],
       'pages':[{'title':'Page','number':'1','page_header':'header.sym','page_data':{'Drawing no. ':'EA-01'}}]}
    r=validate(p,Config(tmp_path,tmp_path))
    assert 'header.sym' in r['source_hashes']
    p['pages'][0]['page_data']['undeclared']='x'
    with pytest.raises(BridgeError):validate(p,Config(tmp_path,tmp_path))

def test_duplicate_or_unbounded_page_fields_are_refused(tmp_path):
    p={'title':'x','pages':[{'title':'x','number':'1'}],'page_data_definitions':['x','x']}
    with pytest.raises(BridgeError):validate(p,Config(tmp_path,tmp_path))
