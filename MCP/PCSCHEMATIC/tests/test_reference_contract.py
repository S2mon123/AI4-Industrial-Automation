import copy,hashlib,json
from pathlib import Path
import pytest
from pcsbridge.config import Config
from pcsbridge.errors import BridgeError
from pcsbridge.reference_contract import validate

def fixture(tmp_path):
    work=tmp_path/'work';work.mkdir();vendor=tmp_path/'vendor';(vendor/'SYMBOL').mkdir(parents=True);(vendor/'SYMBOL/a.sym').write_bytes(b'actual stock')
    def bind(name,data):
        p=work/name;p.write_text(json.dumps(data),'utf8');return {'file':name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    function={'object_id':1,'symbol':'S','pin_geometry':[{'index':0}]}
    a={'schema':'reference-native-audit-2','pages':[{'page':'/1','function_details':[function]}],'placed_edges':[]}
    (work/'a.sym').write_bytes(b'actual stock');h=hashlib.sha256(b'actual stock').hexdigest()
    spec={'schema':'native-reference-rebuild-1','audit':bind('audit.json',a),'graphics':bind('graphics.json',{}),'design':bind('design.json',{}),'vectors':bind('vectors.json',{}),'assets':{'S':{'file':'a.sym','vendor_relative':'a.sym','sha256':h}},'font':'SimSun','pages':[1],'revision':'test'}
    return spec,Config(work,tmp_path/'runtime',executable=vendor/'PCsELcad.exe'),work

def test_reference_and_stock_sources_are_digest_bound(tmp_path):
    spec,cfg,work=fixture(tmp_path);assert validate(spec,cfg)['valid']
    (work/'a.sym').write_bytes(b'changed')
    with pytest.raises(BridgeError) as e:validate(spec,cfg)
    assert e.value.code=='STALE_SOURCE'

def test_unresolved_reference_pin_and_nonfinite_data_are_refused(tmp_path):
    spec,cfg,work=fixture(tmp_path)
    p=work/'audit.json';d=json.loads(p.read_text('utf8'));d['placed_edges']=[{'start_object_id':1,'start_index':2,'end_object_id':1,'end_index':0}];p.write_text(json.dumps(d),'utf8');spec['audit']['sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
    with pytest.raises(BridgeError):validate(spec,cfg)
    d['placed_edges']=[];d['pages'][0]['function_details'][0]['coordinate']=float('nan');p.write_text(json.dumps(d),'utf8');spec['audit']['sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
    with pytest.raises(BridgeError):validate(spec,cfg)

def test_arbitrary_source_role_or_escaping_asset_is_refused(tmp_path):
    spec,cfg,work=fixture(tmp_path);spec['assets']['S']['vendor_relative']='../outside.sym'
    with pytest.raises(BridgeError):validate(spec,cfg)
