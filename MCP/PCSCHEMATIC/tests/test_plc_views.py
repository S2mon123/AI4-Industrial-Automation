import pytest
from pcsbridge.plc_views import parse_views
from pcsbridge.errors import BridgeError

def test_alternative_counter_views_preserve_pin_sections_and_physical_channel_names():
    definitions='REF;POWER§1;[BANK|SINGLE#2];ANALOG#2;'
    pins='I0,I1;1M,,,3L+;I0,I1;{DI++(.0)[I++(O0.0)];}#2;AI0,2M;AI1,2M;'
    views,groups=parse_views(definitions,pins)
    assert len(views)==7 and groups==[{'id':0,'choices':[[2],[3,4]]}]
    assert views[1]['state']==1 and len(views[1]['pin_metadata'])==4
    assert views[3]['pin_metadata']==[{'name':'DI.0','function':'I0.0','io':None}]
    assert views[4]['pin_metadata'][0]['function']=='I0.1'
    assert views[6]['pin_metadata'][0]['name']=='AI1'

def test_unknown_or_incomplete_macro_is_not_guessed():
    with pytest.raises(BridgeError):parse_views('A;[B|C#2];','a;b;c;')
    with pytest.raises(BridgeError):parse_views('A#99;','a;')
