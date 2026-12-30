from copy import deepcopy
from pcsbridge.intent import validate_intent

def plan():
    return {'schema':'pcs-electrical-intent-1','title':'small typed fixture',
            'devices':[{'id':'d1','tag':'-X1'},{'id':'d2','tag':'-X2'}],
            'pages':[{'id':'p1','number':'1','title':'test','symbols':[
                {'id':'s1','device_id':'d1','name':'-X1','pins':[{'id':'out','index':3,'required':True}]},
                {'id':'s2','device_id':'d2','name':'-X2','pins':[{'id':'in','index':4,'required':True}]}]}],
            'nets':[{'id':'N1'}],
            'connections':[{'id':'wire','net_id':'N1','from':{'symbol_id':'s1','pin_id':'out'},'to':{'symbol_id':'s2','pin_id':'in'}}]}

def codes(p):return {x['code'] for x in validate_intent(p)['errors']}

def test_valid_intent_is_offline_only():
    r=validate_intent(plan());assert r['status']=='VALID' and not r['native_connectivity_verified'] and not r['native_read_this_call']

def test_duplicate_tag_between_devices_rejected():
    p=plan();p['devices'][1]['tag']='-X1';assert 'DUPLICATE_DEVICE_TAG' in codes(p)

def test_ambiguous_pin_index_rejected():
    p=plan();p['pages'][0]['symbols'][0]['pins'].append({'id':'other','index':3});assert 'AMBIGUOUS_PIN_INDEX' in codes(p)

def test_unresolved_pin_and_required_dangling_rejected():
    p=plan();p['connections'][0]['to']['pin_id']='missing'
    assert {'PIN_UNRESOLVED','REQUIRED_PIN_DANGLING'}<=codes(p)

def test_duplicate_edges_rejected():
    p=plan();q=deepcopy(p['connections'][0]);q['id']='reverse';q['from'],q['to']=q['to'],q['from'];p['connections'].append(q)
    assert 'DUPLICATE_CONNECTION' in codes(p)

def test_pin_cannot_join_two_named_nets():
    p=plan();p['nets'].append({'id':'N2'});c=deepcopy(p['connections'][0]);c.update(id='another',net_id='N2');p['connections'].append(c)
    assert 'PIN_OR_JUNCTION_IN_MULTIPLE_NETS' in codes(p)

def test_cross_page_is_explicitly_blocked_not_passed():
    p=plan();s=p['pages'][0]['symbols'].pop();p['pages'].append({'id':'p2','symbols':[s]})
    r=validate_intent(p);assert r['status']=='BLOCKED' and not r['native_connectivity_verified']

def test_explicit_terminal_signal_pair_is_typed_but_not_native_proof():
    p=plan();s=p['pages'][0]['symbols'].pop();p['pages'].append({'id':'p2','number':'2','symbols':[s]})
    c=p['connections'][0];c['via_reference']={'signal_name':'EA_TEST','file':'signal.sym','from_mm':[100,90],'to_mm':[100,150]}
    r=validate_intent(p);assert r['status']=='VALID' and not r['native_connectivity_verified']
    p['pages'][0]['symbols'][0]['pins'][0]['index']=2
    assert 'SIGNAL_TERMINAL_PORT_UNVERIFIED' in codes(p)
    c['via_reference']['from_mm']=[float('nan'),0]
    assert 'SIGNAL_POSITION_INVALID' in codes(p)

def test_crossover_requires_explicit_no_join():
    p=plan();p['crossovers']=[{'connection_a':'wire','connection_b':'wire','connected':True}]
    assert 'JUNCTION_MUST_BE_EXPLICIT' in codes(p)
