from copy import deepcopy
from pcsbridge.topology import compare_intent

def fixture():
    def spec(id,name,x,index):return {'id':id,'device_id':id,'name':name,'x_mm':x,'y_mm':100,'pins':[{'id':'p','index':index}]}
    plan={'verification_mode':'native-net-paths-1','pages':[
      {'id':'p1','number':'1','title':'source','symbols':[spec('a','-XA',100,3)]},
      {'id':'p2','number':'2','title':'target1','symbols':[spec('b','-XB',100,4)]},
      {'id':'p3','number':'3','title':'target2','symbols':[spec('c','-XC',100,4)]}],
      'connections':[{'id':'ab','net_id':'N1','from':{'symbol_id':'a','pin_id':'p'},'to':{'symbol_id':'b','pin_id':'p'},'via_reference':{'signal_name':'EA_AB','from_mm':[100,80],'to_mm':[100,80]}},
                     {'id':'ac','net_id':'N1','from':{'symbol_id':'a','pin_id':'p'},'to':{'symbol_id':'c','pin_id':'p'},'via_reference':{'signal_name':'EA_AC','from_mm':[120,80],'to_mm':[100,80]}}]}
    def sym(h,name,x,y,count,kind=11):return {'handle':h,'name':name,'position_mm':[x,y,0],'rotation':0,'symbol_type':kind,'with_reference':True,'pins':[{'electrical':True,'name':'0'} for _ in range(count)]}
    a=sym(1,'-XA',100,100,5);b=sym(2,'-XB',100,100,5);c=sym(3,'-XC',100,100,5)
    portal=sym(10,'EA_AB',100,80,1,10)
    snapshot={'capture_scope':'single-open-document','pages':[
      {'number':'1','title':'source','line_count':2,'symbols':[a,portal,sym(11,'EA_AC',120,80,1,10)]},
      {'number':'2','title':'target1','line_count':1,'symbols':[b,sym(12,'EA_AB',100,80,1,10)]},
      {'number':'3','title':'target2','line_count':1,'symbols':[c,sym(13,'EA_AC',100,80,1,10)]}],
      'native_lists':{'terminals':{'status':'PASS','rows':[]},'cables':{'status':'PASS','rows':[]}}}
    for symbol,pin in ((a,3),(b,4),(c,4)):
        snapshot['native_lists']['terminals']['rows'].append([{'datatype':4,'symbol':symbol,'pin_index':pin},{'datatype':0,'symbol':portal,'pin_index':0}])
    return plan,snapshot

def test_explicit_native_signal_node_proves_multistep_paths():
    plan,snapshot=fixture();result=compare_intent(plan,snapshot)
    assert result['status']=='PASS' and result['proven_native_edges']==2 and result['direct_native_edges']==0
    assert result['proven_connections_via_intermediate_nodes']==2
    assert all(step['native_evidence_indices'] for path in result['path_evidence'] for step in path['steps'])
    plan.pop('verification_mode');assert compare_intent(plan,snapshot)['status']=='FAIL' # strict mode remains strict

def test_name_and_geometry_do_not_prove_missing_native_relation():
    plan,snapshot=fixture();snapshot['native_lists']['terminals']['rows'].pop()
    result=compare_intent(plan,snapshot);assert result['status']=='PARTIAL' and result['proven_native_edges']==1

def test_unknown_intermediate_node_and_cross_net_relation_are_failures():
    plan,snapshot=fixture()
    snapshot['native_lists']['terminals']['rows'][0][1]['symbol']={'handle':999}
    assert compare_intent(plan,snapshot)['status']=='FAIL'
    plan,snapshot=fixture();plan['connections'][1]['net_id']='OTHER'
    result=compare_intent(plan,snapshot)
    assert result['status']=='FAIL' and any(d['code']=='CROSS_NET_NATIVE_RELATION' for d in result['differences'])

def test_native_non_electrical_node_is_not_a_valid_path():
    plan,snapshot=fixture();snapshot['pages'][0]['symbols'][1]['pins'][0]['electrical']=False
    assert compare_intent(plan,snapshot)['status']=='FAIL'

def test_native_group_alias_or_missing_group_is_a_failure():
    plan,snapshot=fixture();plan['devices']=[{'id':x,'tag':'-X'+x.upper()} for x in ('a','b','c')]
    for page,group in zip(snapshot['pages'],(1,2,3)):page['symbols'][0]['component_group']=group
    assert compare_intent(plan,snapshot)['status']=='PASS'
    snapshot['pages'][1]['symbols'][0]['component_group']=1
    assert any(d['code']=='NATIVE_DEVICE_GROUP_ALIAS' for d in compare_intent(plan,snapshot)['differences'])
    snapshot['pages'][1]['symbols'][0]['component_group']=0
    assert any(d['code']=='NATIVE_DEVICE_GROUP_MISSING' for d in compare_intent(plan,snapshot)['differences'])
