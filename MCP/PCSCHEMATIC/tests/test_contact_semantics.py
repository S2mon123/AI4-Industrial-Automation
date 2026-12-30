import pytest
from pcsbridge.catalog_corrections import contact_corrections,OVERLOAD_ARTICLE,OVERLOAD_DATABASE
from pcsbridge.errors import BridgeError

def test_overload_contacts_are_corrected_only_for_reviewed_catalogue():
    rules=contact_corrections(OVERLOAD_ARTICLE,OVERLOAD_DATABASE,'H7309-03;07-09-03A01;07-09KC3','1,2,3,4,5,6;95,96;97,98')
    assert rules[1]['expected_symbol_type']==5 and rules[1]['pin_names']==['95','96']
    assert rules[2]['expected_symbol_type']==4 and rules[2]['pin_names']==['97','98']
    assert contact_corrections('other','other','other','other')=={}
    with pytest.raises(BridgeError):contact_corrections(OVERLOAD_ARTICLE,'changed','H7309-03;07-09-03A01;07-09KC3','1,2,3,4,5,6;95,96;97,98')
