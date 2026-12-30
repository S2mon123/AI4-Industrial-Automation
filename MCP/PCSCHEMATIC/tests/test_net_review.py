import copy
import pytest
from pcsbridge.net_review import validate,compare
from pcsbridge.errors import BridgeError
from pcsbridge.measurements import safe_position,native_paths

def endpoint(name,pin=0):return {'page':1,'name':name,'position_mm':[{'A':10,'B':20,'C':30,'D':40}[name],10],'pin':pin}
def spec():return {'schema':'pcs-native-net-review-1','source':'inputs/design.pro','source_sha256':'a'*64,'connections':[{'id':'ab','from':endpoint('A'),'to':endpoint('B')},{'id':'cd','from':endpoint('C'),'to':endpoint('D')}],'isolated_pairs':[{'id':a+'-not-'+b,'from':endpoint(a),'to':endpoint(b)} for a in 'AB' for b in 'CD']}
def sym(name,h):return {'name':name,'handle':h,'position_mm':endpoint(name)['position_mm']+[0],'pins':[{'electrical':True}]}
def native():
    symbols=[sym(n,i) for i,n in enumerate('ABCD',1)]
    def row(a,b):return [{'datatype':4,'symbol':symbols[a-1],'pin_index':0},{'datatype':0,'symbol':symbols[b-1],'pin_index':0}]
    return {'pages':[{'symbols':symbols}],'native_lists':{'terminals':{'status':'PASS','rows':[row(1,2),row(3,4)]},'cables':{'status':'PASS','rows':[]}}}
GUARD={k:True for k in ('source_file_unchanged','original_symbols_preserved','original_stroke_unions_preserved','original_texts_preserved','stored_design_geometry_and_styles_preserved')}

def test_declared_native_pairs_and_all_cross_net_negatives():
    s=spec();validate(s);r=compare(s,native(),GUARD)
    assert r['status']=='PASS' and r['proven_connections']==2 and r['negative_cross_net_pairs_checked']==4

def test_geometry_or_shared_names_never_add_a_missing_native_edge():
    d=native();d['native_lists']['terminals']['rows']=[]
    r=compare(spec(),d,GUARD)
    assert r['status']=='PARTIAL' and r['proven_connections']==0

def test_undeclared_wire_fragments_are_not_assumed_to_be_isolated_nets():
    s=spec();s.pop('isolated_pairs');r=compare(s,native(),GUARD)
    assert r['status']=='PARTIAL' and r['declared_connections_verified'] and r['negative_cross_net_pairs_checked']==0

def test_unexpected_actual_cross_net_path_fails():
    d=native();symbols=d['pages'][0]['symbols'];d['native_lists']['terminals']['rows'].append([{'datatype':4,'symbol':symbols[1],'pin_index':0},{'datatype':0,'symbol':symbols[2],'pin_index':0}])
    r=compare(spec(),d,GUARD)
    assert r['status']=='FAIL' and r['unexpected_native_paths']

def test_declared_input_rejects_self_duplicate_ambiguous_and_nonfinite():
    for mutate in [lambda s:s['connections'].append(copy.deepcopy(s['connections'][0])),lambda s:s['connections'][0].update(to=endpoint('A')),lambda s:s['connections'][0]['from'].update(position_mm=[float('nan'),10]),lambda s:s['connections'][0]['from'].update(pin=True)]:
        s=spec();mutate(s)
        with pytest.raises(BridgeError):validate(s)

def test_preservation_failure_cannot_be_promoted_by_matching_pairs():
    r=compare(spec(),native(),{**GUARD,'original_symbols_preserved':False})
    assert r['status']=='FAIL' and not r['full_native_connectivity_verified']

def test_probe_position_stays_clear_of_existing_pins_and_other_wires():
    offsets=[(1,-1),(1.2,-1),(1.4,-1),(1.8,-1)]
    points=[[10,0,0],[10,100,0]]
    r=safe_position(points,[([0,50,0],[20,50,0])],[[10,0,0],[10,100,0]],offsets)
    assert r and r['position_mm'][1]!=50
    assert safe_position([[0,0,0],[1,1,0]],[],[],offsets) is None

def test_only_recorded_virtual_edge_steps_can_join_separate_native_nets():
    d=native();p,_,_,_=native_paths(d);assert p((1,0),(4,0)) is None
    d['measurement_extra_edges']=[{'edge':[[2,0],[3,0]],'observation_phase':'native-reciprocal-electrical-signal-references','source_reference_value':'/2.1','target_reference_value':'/1.1'}]
    p,_,_,_=native_paths(d);r=p((1,0),(4,0));assert len(r['steps'])==3 and all(s['native_evidence_indexes'] for s in r['steps'])
