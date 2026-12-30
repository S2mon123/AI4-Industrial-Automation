import json
from types import SimpleNamespace
import pytest
from pcsbridge.capability_plans import mechanical,pneumatic,read_plan
from pcsbridge.errors import BridgeError
from pcsbridge.inventory import summarize,export

def layout(*items):return {'schema':'pcs-mechanical-layout-1','title':'Teaching','items':list(items)}
def item(tag='-A',**kwargs):return {'tag':tag,'kind':'teaching_envelope','position_mm':[10,10],'dimensions_mm':[20,30],'provenance':'explicit teaching dimensions',**kwargs}

def test_mechanical_rejects_manufacturer_claims_and_overlaps():
    with pytest.raises(BridgeError):mechanical(layout(item(article='invented')))
    with pytest.raises(BridgeError,match='overlap'):mechanical(layout(item(),item('-B',position_mm=[15,15])))
    with pytest.raises(BridgeError):mechanical(layout(item(dimensions_mm=[True,10])))
    with pytest.raises(BridgeError):mechanical(layout(item(scale=float('nan'))))
    with pytest.raises(BridgeError):mechanical(layout(item(rotation=450)))

def test_rotated_envelope_and_rail_are_not_false_overlap():
    rows,_=mechanical(layout(item(rotation=900),item('-B',position_mm=[20,10]),item('-R',kind='teaching_rail',position_mm=[0,15],dimensions_mm=[100,10])))
    assert len(rows['items'])==3

class DB:
    def __init__(self,path,definition):self.path=path;self.definition=definition
    def prepare(self):return self.path,{'article_field':'EAN','layout_symbol_field':'MEC','type_field':'TYPE','source_sha256':'a'*64,'snapshot':str(self.path)}
    def search(self,*a,**k):return {'rows':[{'EAN':'real','MEC':self.definition,'TYPE':'native'}],'has_more':False}

def test_catalog_dimensions_are_bound_to_db_and_decimal_comma(tmp_path):
    row={'tag':'-K1','kind':'catalog_envelope','position_mm':[10,10],'article':'real'}
    spec,sources=mechanical(layout(row),DB(tmp_path/'data.mdb','#x45mmy57,5mm'))
    assert spec['items'][0]['dimensions_mm']==[45,57.5] and sources['database'][1]=='a'*64
    with pytest.raises(BridgeError):mechanical(layout(dict(row,dimensions_mm=[1,2])),DB(tmp_path/'data.mdb','#x45mmy57,5mm'))
    with pytest.raises(BridgeError):mechanical(layout(row),DB(tmp_path/'data.mdb','unresolved_macro.sym'))

def symbol(name,group,handle,article='real'):
    return {'name':name,'component_group':group,'handle':handle,'article':article,'type':'T','symbol_type':0,'pins':[]}

def test_design_counts_deduplicate_views_not_two_devices():
    ss=[symbol('-K1',1,1),symbol('-K1',1,2),symbol('-K2',2,3)]
    result=summarize({'pages':[{'number':'1','symbols':ss}]})
    assert result['status']=='PASS'
    assert len(result['devices'])==2 and result['articles'][0]['design_instance_count']==2
    assert result['articles'][0]['representation_count']==3
    assert result['articles'][0]['procurement_quantity'] is None

def test_group_conflict_and_unassigned_are_unknown_not_invented():
    result=summarize({'pages':[{'number':'1','symbols':[symbol('-K1',1,1),symbol('-K2',1,2),symbol('-B',0,3)]}]})
    assert result['status']=='PARTIAL'
    assert all(d['design_instance_count'] is None for d in result['devices'])

def test_gas_requires_frozen_native_assets_and_negative_controls(monkeypatch,tmp_path):
    from pcsbridge import v17_assets
    monkeypatch.setattr(v17_assets,'choose',lambda *a:(tmp_path/'stock.sym',{'sha256':'a'*64},{}))
    a={'id':'A','name':'-A','relative':'SYMBOL/IECPNEU/stock.sym','sha256':'a'*64,'position_mm':[0,0]}
    end=lambda s,p:{'symbol_id':s,'pin':p,'expected_name':str(p)}
    spec={'schema':'pcs-pneumatic-diagram-1','title':'Gas','symbols':[a,dict(a,id='B',name='-B')],'connections':[{'id':'path','from':end('A',0),'to':end('B',0)}],'isolated_pairs':[{'id':'negative','from':end('A',1),'to':end('B',1)}]}
    assert len(pneumatic(spec,None)[1])==2
    with pytest.raises(BridgeError):pneumatic(dict(spec,isolated_pairs=[]),None)
    bad=dict(spec,isolated_pairs=[{'id':'negative','from':end('A',0),'to':end('B',0)}])
    with pytest.raises(BridgeError):pneumatic(bad,None)
    with pytest.raises(BridgeError):pneumatic(dict(spec,symbols=[dict(a,id='__plan__'),dict(a,id='B',name='-B')]),None)

def test_report_csv_never_executes_article_formula(tmp_path):
    ss=[symbol('=device',1,1,article='=cmd')]
    snapshot={'pages':[{'number':'1','symbols':ss}],'native_lists':{},'sha256':'a'*64,'capture_scope':'single-open-document'}
    result=export(tmp_path,snapshot)
    assert "'=cmd" in (tmp_path/'design-articles.csv').read_text('utf-8-sig')
    assert not result['procurement_quantities_verified']

def test_plc_reference_views_deduplicate_but_data_symbols_are_not_io():
    a=symbol('-PLC1',1,1);a['symbol_type']=12;a['pins']=[{'index':0,'name':'DIa.0','function':'I0.0'}]
    b=dict(a,handle=2);data=dict(a,handle=3,symbol_type=13)
    result=summarize({'pages':[{'number':'1','symbols':[a,b,data]}]})
    assert len(result['io'])==1 and result['io'][0]['representation_count']==2

def test_report_refresh_rejects_unfrozen_source_and_fake_expected_values(tmp_path):
    from pcsbridge.report_refresh import prepare
    from pcsbridge.config import Config
    source=tmp_path/'input.pro';source.write_bytes(b'native')
    cfg=Config(tmp_path,tmp_path/'runtime')
    plan={'schema':'pcs-native-report-refresh-1','source':'input.pro','source_sha256':'0'*64,'reports':[]}
    with pytest.raises(BridgeError,match='hash-bound'):prepare(plan,cfg)

def test_public_contract_has_all_new_operations():
    from pcsbridge.contracts import validate_request
    for operation in ('create_mechanical_layout','create_pneumatic_diagram','export_design_inventory','regenerate_reports'):
        validate_request(operation,{'filename':'plans/test.json','sha256':'a'*64,'job_id':'new'})
        with pytest.raises(BridgeError):validate_request(operation,{'filename':'a','sha256':'a','job_id':'b','bypass':True})
