import pytest
from pcsbridge.text_layout import validate,matches
from pcsbridge.errors import BridgeError
from copy import deepcopy

def test_display_contract_refuses_identity_or_incomplete_coordinates():
    for value in ({'value':'other net'},{'x_mm':1},{'height_mm':float('nan')},{'rotation':3600},{'height_mm':.5}):
        with pytest.raises(BridgeError):validate(value)
    validate({'x_mm':25,'y_mm':100,'rotation':0,'height_mm':1.6})

def test_saved_display_coordinates_are_checked_without_changing_names():
    assert matches({'x_mm':25,'y_mm':100,'rotation':0,'height_mm':1.6},{'position_mm':[25,100,0],'rotation':0,'height_mm':1.6,'value':'same'})
    assert not matches({'x_mm':25,'y_mm':100},{'position_mm':[25,100,1]})

def test_alignment_is_explicit_bounded_and_checked():
    for value in (-1,9,True,'left'):
        with pytest.raises(BridgeError):validate({'origin':value})
    validate({'origin':2})
    assert matches({'origin':2},{'origin':2})
    assert not matches({'origin':2},{'origin':0})

def test_unselected_label_or_value_and_font_change_is_refused():
    from pcsbridge.text_layout import verify_scope
    a={'pages':[{'symbols':[{'name':'A','position_mm':[0,0,0],'name_text_layout':{'value':'A','font':'Arial','height_mm':2}},
                           {'name':'B','position_mm':[10,0,0],'name_text_layout':{'value':'B','font':'Arial','height_mm':2}}]}]}
    edits=[{'page':1,'symbol':'A','name_text':{'height_mm':1.8}}];b=deepcopy(a);b['pages'][0]['symbols'][0]['name_text_layout']['height_mm']=1.8
    assert verify_scope(a,b,edits)
    b['pages'][0]['symbols'][1]['name_text_layout']['height_mm']=1.8
    with pytest.raises(BridgeError):verify_scope(a,b,edits)
    b=deepcopy(a);b['pages'][0]['symbols'][0]['name_text_layout']['value']='renamed net'
    with pytest.raises(BridgeError):verify_scope(a,b,edits)
