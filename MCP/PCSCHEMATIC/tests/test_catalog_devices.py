import pytest
from pcsbridge.catalog_devices import representation_coverage,prepare
from pcsbridge.errors import BridgeError

def inventory(n):return [{'index':i} for i in range(n)]

def test_all_contactor_representations_required_for_complete_device():
    assert representation_coverage(inventory(3),[],[0,1,2])['status']=='PASS'
    r=representation_coverage(inventory(3),[],[0,2]);assert r['status']=='PARTIAL' and r['missing_mandatory_indexes']==[1]

def test_one_complete_plc_alternative_not_both_and_not_a_partial_bank():
    groups=[{'id':0,'choices':[[1],[2,3]]}]
    assert representation_coverage(inventory(5),groups,[0,1,4])['status']=='PASS'
    assert representation_coverage(inventory(5),groups,[0,2,3,4])['status']=='PASS'
    assert representation_coverage(inventory(5),groups,[0,2,4])['status']=='PARTIAL'
    with pytest.raises(BridgeError):representation_coverage(inventory(5),groups,[0,1,2,3,4])

def test_duplicate_and_unknown_catalog_indexes_are_refused():
    for indices in ([0,0],[0,8]):
        with pytest.raises(BridgeError):representation_coverage(inventory(3),[],indices)

def test_bad_placements_fail_before_any_database_read():
    class DB:
        def component(self,*args):raise AssertionError('Database must not be read')
    for p in ([{'symbol_index':True,'page':1,'x_mm':0,'y_mm':0}],[{'symbol_index':0,'page':1,'x_mm':float('inf'),'y_mm':0}]):
        with pytest.raises(BridgeError):prepare(DB(),'real',p)
