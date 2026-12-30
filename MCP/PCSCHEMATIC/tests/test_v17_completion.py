import copy,hashlib,json
from pathlib import Path
from types import SimpleNamespace
import pytest
from pcsbridge.errors import BridgeError
from pcsbridge.capability_plans import mechanical,pneumatic
from pcsbridge.source_pages import group_for
from pcsbridge.inventory import summarize
from pcsbridge.report_refresh import bom_rows

def item(tag,**kwargs):return {'tag':tag,'kind':'teaching_envelope','dimensions_mm':[40,50],'provenance':'Explicit teaching dimensions',**kwargs}
def test_auto_layout_wrap_and_rotated_origin():
    plan={'schema':'pcs-mechanical-layout-1','title':'Layout','autoplace':{'origin_mm':[10,20],'width_mm':100,'item_gap_mm':10,'row_gap_mm':15},'items':[item('A'),item('B',rotation=900),item('C')]}
    data,_=mechanical(plan)
    assert data['items'][0]['position_mm']==[10,20]
    assert data['items'][1]['position_mm']==[110,20] # rotated library origin at right edge
    assert data['items'][2]['position_mm']==[10,85]
    with pytest.raises(BridgeError):mechanical(dict(plan,autoplace=dict(plan['autoplace'],width_mm=20)))

def test_factory_title_block_requires_a_bounded_explicit_sheet_title():
    from pcsbridge.capability_plans import page_title
    with pytest.raises(BridgeError):page_title({'title':'long '*20,'page_header':{}})
    page_title({'title':'long '*20,'page_header':{},'page_title':'Cabinet overview'})
    with pytest.raises(BridgeError):page_title({'title':'normal','page_title':'a'*51})

def test_existing_device_binding_cannot_alias_different_article_or_group():
    devices={'-K1':[{'component_group':17,'article':'REAL','type':'T'},{'component_group':17,'article':'REAL','type':'T'}]}
    assert group_for('-K1','REAL','T',devices,25,True)==(17,25)
    assert group_for('-NEW','','',devices,25)==(25,26)
    with pytest.raises(BridgeError,match='explicit'):group_for('-K1','REAL','T',devices,25)
    with pytest.raises(BridgeError):group_for('-K1','FAKE','T',devices,25,True)
    devices['-K1'][1]['component_group']=18
    with pytest.raises(BridgeError):group_for('-K1','REAL','T',devices,25,True)
    with pytest.raises(BridgeError):group_for('-MISSING','REAL','T',devices,25,True)

def test_native_bom_quantities_read_from_exact_rows_and_keep_purchase_unknown():
    def field(no,display,y):return {'owner':'header','data_no':no,'display':display,'position_mm':[20,y,0]}
    rows=bom_rows([field(63,'article-A',100),field(62,'type-A',100),field(69,'2',100),field(63,'article-B',90),field(69,'1',90)])
    assert {r['article']:r['native_design_quantity'] for r in rows}=={'article-A':'2','article-B':'1'}
    assert all(r['procurement_quantity'] is None for r in rows)
    conflicting=bom_rows([field(63,'A',10),field(63,'B',10),field(69,'1',10)])
    assert conflicting[0]['status']=='PARTIAL' and conflicting[0]['article'] is None

def test_report_reuse_requires_actual_filled_values_and_quantity_checks():
    from pcsbridge.report_refresh import filled_status
    assert filled_status({'model':True},False,True,{'article':True})=='PASS'
    assert filled_status({'model':True},False,False,{'article':True})=='PARTIAL'
    assert filled_status({'model':False},False,True,{})=='PARTIAL'
    assert filled_status({'model':True},True,False,{'article':False})=='PARTIAL'

def test_bom_parallel_tables_and_pages_are_never_merged_by_height():
    def f(page,no,value,x):return {'page':page,'owner':'header','data_no':no,'display':value,'position_mm':[x,240,0]}
    data=[f('9',63,'A',5),f('9',69,'1',172),f('9',62,'TA',41),f('9',63,'B',205),f('9',69,'2',372),f('9',62,'TB',241),f('10',63,'C',5),f('10',69,'3',172),f('10',62,'TC',41)]
    rows=bom_rows(data)
    assert {r['article']:r['native_design_quantity'] for r in rows}=={'A':'1','B':'2','C':'3'}
    assert {r['page'] for r in rows}=={'9','10'}

def test_header_field_declarations_use_only_actual_firstdata_bindings():
    from pcsbridge.header_fields import required
    raw=b'.PCsCADSymbol header.SYM 0\n.Field "Customer name" 0\n.Fdata "" 10 0\n.Field "Approved date" 0\n.Fdata "" 20 0\n.Field Title 0\n.Fdata "" 23 0\n.Field "Customer name" 0\n.Fdata "" 10 0\n.end\n'
    assert required(raw)=={'ProjectDataDefs':['Customer name'],'PageDataDefs':['Approved date'],'SymbolDataDefs':[]}

def test_inventory_duplicate_tags_do_not_manufacture_buy_counts():
    def s(group,handle,role=''):return {'name':'-K1','article':'A','type':'T','component_group':group,'handle':handle,'pins':[],'symbol_type':14,'engiaxis_role':role}
    value=summarize({'pages':[{'number':'1','symbols':[s(1,1),s(2,2),s(3,3,'layout-aid')]}]})
    assert len(value['devices'])==2 and value['status']=='PARTIAL'
    assert value['articles'][0]['design_instance_count'] is None
    assert any(i['code']=='DUPLICATE_TAG_ACROSS_NATIVE_GROUPS' for i in value['issues'])

def test_native_module_source_and_binary_are_bound_and_tampering_is_refused(tmp_path,monkeypatch):
    import pcsbridge.native_report_module as mod
    binary,manifest=mod.verified_binary()
    assert manifest['baseline'].startswith('PCSCHEMATIC Automation V17')
    root=tmp_path/'module';(root/'prebuilt').mkdir(parents=True)
    (root/'module.json').write_bytes((mod.ROOT/'module.json').read_bytes())
    (root/'EngiAxisV17Reports.lpr').write_bytes((mod.ROOT/'EngiAxisV17Reports.lpr').read_bytes())
    (root/'prebuilt/EngiAxisV17Reports.dll').write_bytes(binary.read_bytes()+b'changed')
    monkeypatch.setattr(mod,'ROOT',root)
    with pytest.raises(BridgeError,match='differs'):mod.verified_binary()

def test_repository_dependency_entry_matches_strict_hash_lock():
    root=Path(__file__).resolve().parents[1]
    pinned=[line.split(' --hash=',1)[0].strip() for line in (root/'requirements.lock').read_text('utf8').splitlines() if line and not line.startswith('#')]
    assert (root/'requirements.txt').read_text('utf8').splitlines()==pinned

def test_pneumatic_profile_rejects_relabelled_body_unreviewed_operators(monkeypatch,tmp_path):
    from pcsbridge import v17_assets
    from pcsbridge.pneumatic_assembly import PROFILE,HASHES
    monkeypatch.setattr(v17_assets,'choose',lambda *a:(tmp_path/'source.sym',{'sha256':a[-1]},{}))
    operator=lambda role:{'relative':'SYMBOL/IECPNEU/'+role+'.SYM','sha256':HASHES[role]}
    valve={'id':'V','name':'-V1','relative':'SYMBOL/IECPNEU/body.SYM','sha256':HASHES['body'],'position_mm':[10,10],'assembly':{'profile':PROFILE,'spring':operator('spring'),'solenoid':operator('solenoid')}}
    second={'id':'A','name':'-A1','relative':'SYMBOL/IECPNEU/cylinder.SYM','sha256':'a'*64,'position_mm':[50,50]}
    end=lambda id,pin:{'symbol_id':id,'pin':pin,'expected_name':str(pin)}
    plan={'schema':'pcs-pneumatic-diagram-1','title':'Native composition','symbols':[valve,second],'connections':[{'id':'line','from':end('V',0),'to':end('A',0)}],'isolated_pairs':[{'id':'negative','from':end('V',1),'to':end('A',1)}]}
    checked,sources=pneumatic(plan,None)
    assert len(sources)==4 and checked['symbols'][0]['assembly']['profile']==PROFILE
    valid=copy.deepcopy(plan);valid['symbols'][1]['name_text_mm']=[70,80];assert pneumatic(valid,None)[0]['symbols'][1]['name_text_mm']==[70,80]
    bad=copy.deepcopy(plan);bad['symbols'][1]['name_text_mm']=[float('nan'),80]
    with pytest.raises(BridgeError):pneumatic(bad,None)
    bad=copy.deepcopy(plan);bad['symbols'][0]['assembly']['spring']['sha256']='0'*64
    with pytest.raises(BridgeError):pneumatic(bad,None)
    bad=copy.deepcopy(plan);bad['symbols'][0]['id']='__project__'
    with pytest.raises(BridgeError):pneumatic(bad,None)
