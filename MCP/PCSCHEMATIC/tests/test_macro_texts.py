from pathlib import Path
import pytest
from pcsbridge.catalog_macro import expand_counts,primary_view,repeated_symbols
from pcsbridge.errors import BridgeError
from pcsbridge.plans import validate
from pcsbridge.config import Config

def test_vendor_counter_group_separator_not_empty_port():
    assert expand_counts('{DIa++(.0)[I++(O0.0)/I:IP],}#8,END').count(',,')==0
    s=expand_counts('{DIa++(.0)[I++(O0.0)/I:IP],}#8,END')
    assert s.startswith('DIa.0[I0.0/I:IP]') and 'DIa.7[I0.7/I:IP]' in s

def test_macro_source_files_remain_digest_bound(tmp_path):
    (tmp_path/'CPU.PCS').write_text('CPU;other;',encoding='utf16')
    (tmp_path/'CPU.PIN').write_text('{DI++(.0)[I++(O0.0)/I:IP],}#2,L+,M;',encoding='utf16')
    name,pins,sources,_=primary_view('FILE=CPU.PCS','FILE=CPU.PIN',tmp_path)
    assert name=='CPU' and [p['name'] for p in pins]==['DI.0','DI.1','L+','M'] and len(sources)==2

def test_file_macro_traversal_rejected(tmp_path):
    with pytest.raises(BridgeError):primary_view('FILE=../cpu.pcs','FILE=cpu.pin',tmp_path)

def test_repeated_physical_contact_functions_keep_distinct_pin_segments():
    symbols,pins=repeated_symbols('07-15Q01;07-02-01#2','A1,A2,S11,S12,S21,S22,S33,S34;13,14;23,24')
    assert symbols==['07-15Q01','07-02-01','07-02-01']
    assert pins[1:] == ['13,14','23,24']
    with pytest.raises(BridgeError):repeated_symbols('CONTACT#999','')

def test_literal_power_view_keeps_empty_physical_ports_and_catalog_state(tmp_path):
    from pcsbridge.catalog_macro import literal_view
    (tmp_path/'CPU.PCS').write_text('PRIMARY;POWER§1;COMM;[UNSUPPORTED|ALT];','utf8')
    (tmp_path/'CPU.PIN').write_text('I0;1M,,,,3L+,3M,,;X1[MPI];','utf8')
    name,pins,sources,definitions,state=literal_view('FILE=CPU.PCS','FILE=CPU.PIN',tmp_path,1)
    assert name=='POWER' and state==1 and len(pins)==8 and pins[4]['name']=='3L+'
    with pytest.raises(BridgeError):literal_view('FILE=CPU.PCS','FILE=CPU.PIN',tmp_path,2)

def test_absent_signal_function_is_null_and_api_errors_propagate():
    from types import SimpleNamespace
    from pcsbridge.native import connection_function
    assert connection_function(SimpleNamespace(ConnectionTexts=SimpleNamespace(FunctionText=None))) is None
    assert connection_function(SimpleNamespace(ConnectionTexts=SimpleNamespace(FunctionText=SimpleNamespace(Value='I0.0'))))=='I0.0'
    with pytest.raises(AttributeError):connection_function(SimpleNamespace())

def test_overload_correction_is_limited_to_exact_source_and_article():
    from pcsbridge.catalog_corrections import pin_assignment,OVERLOAD_SYMBOL_SHA256
    c=pin_assignment('4011209393073',0,OVERLOAD_SYMBOL_SHA256)
    assert c['catalog_to_native_index']==[0,1,2,3,5,4]
    assert pin_assignment('4011209393073',0,'different') is None
    assert pin_assignment('4011209393073',1,OVERLOAD_SYMBOL_SHA256) is None
    assert pin_assignment('other',0,OVERLOAD_SYMBOL_SHA256) is None

def test_native_text_plan_uses_no_fake_symbol(tmp_path):
    p={'title':'Text','pages':[{'number':'1','title':'Text','texts':[{'id':'t','value':'Native title','x_mm':20,'y_mm':250,'font':'Arial','height_mm':4}]}]}
    r=validate(p,Config(tmp_path,tmp_path));assert r['source_hashes']=={}
    p['pages'][0]['texts'][0]['height_mm']=100
    with pytest.raises(BridgeError):validate(p,Config(tmp_path,tmp_path))
