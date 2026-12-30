import copy
import pytest
from pcsbridge.config import Config
from pcsbridge.errors import BridgeError
from pcsbridge.plans import validate

def make(tmp):
    (tmp/'box.sym').write_text('.PCsCADSymbol box V17.0\n.polyline 1 0 0\n.Point 0 -5000 -5000 0\n.Point 0 5000 5000 0\n.end\n','utf8')
    return {'title':'Layout','pages':[{'number':'1','title':'Page','symbols':[{'id':'a','name':'-A','file':'box.sym','x_mm':20,'y_mm':20},{'id':'b','name':'-B','file':'box.sym','x_mm':50,'y_mm':20}]}]}

def test_actual_symbol_envelopes_and_out_of_paper_centers_are_checked(tmp_path):
    cfg=Config(tmp_path,tmp_path/'runtime');plan=make(tmp_path)
    assert validate(plan,cfg)['layout_preflight']['status']=='PASS'
    for x in [5000,2]:
        bad=copy.deepcopy(plan);bad['pages'][0]['symbols'][0]['x_mm']=x
        with pytest.raises(BridgeError) as e:validate(bad,cfg)
        assert e.value.code=='LAYOUT_CONFLICT'

def test_overlaps_not_just_equal_centers_are_refused(tmp_path):
    cfg=Config(tmp_path,tmp_path);plan=make(tmp_path)
    for x in [20,25]:
        bad=copy.deepcopy(plan);bad['pages'][0]['symbols'][1]['x_mm']=x
        with pytest.raises(BridgeError):validate(bad,cfg)

def test_declared_area_is_an_envelope_not_a_native_page_format_claim(tmp_path):
    cfg=Config(tmp_path,tmp_path);plan=make(tmp_path);plan['pages'][0]['drawing_area_mm']=[0,0,30,30]
    with pytest.raises(BridgeError):validate(plan,cfg)
    plan['pages'][0]['drawing_area_mm']=[0,0,100,100]
    result=validate(plan,cfg)['layout_preflight']
    assert result['pages'][0]['native_paper_format_verified'] is False


def test_route_waypoints_cannot_escape_the_declared_working_area(tmp_path):
    from pcsbridge.plan_layout import check
    cfg=Config(tmp_path,tmp_path);plan=make(tmp_path);plan['pages'][0]['id']='p'
    plan['connections']=[{'id':'route','from':{'symbol_id':'a'},'to':{'symbol_id':'b'},'via_mm':[[5000,20]]}]
    with pytest.raises(BridgeError) as e:check(plan,cfg)
    assert any(i['code']=='WIRE_ROUTE_OUTSIDE_DRAWING_AREA' for i in e.value.details['issues'])
