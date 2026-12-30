from copy import deepcopy
from pcsbridge.routing import validate_routes
from pcsbridge.topology import compare_intent

def test_crossing_is_not_silently_promoted_to_join():
    routes=[{'id':'a','page':'1','points':[(0,0,0),(10,0,0)],'endpoints':[('a',0),('b',0)]},
            {'id':'b','page':'1','points':[(5,-5,0),(5,5,0)],'endpoints':[('c',0),('d',0)]}]
    pins={('a',0):(0,0,0),('b',0):(10,0,0),('c',0):(5,-5,0),('d',0):(5,5,0)}
    assert any(x['code']=='NATIVE_JUNCTION_OR_CROSSOVER_REQUIRED' for x in validate_routes(routes,pins))

def test_route_touching_undeclared_pin_is_refused():
    r=[{'id':'a','page':'1','points':[(0,0,0),(10,0,0)],'endpoints':[('a',0),('b',0)]}]
    assert validate_routes(r,{('a',0):(0,0,0),('b',0):(10,0,0),('extra',0):(5,0,0)})[0]['code']=='UNDECLARED_PIN_INTERSECTION'

def test_declared_crossover_allows_only_proper_interior_crossing():
    routes=[{'id':'a','page':'1','points':[(0,0,0),(10,0,0)],'endpoints':[('a',0),('b',0)]},
            {'id':'b','page':'1','points':[(5,-5,0),(5,5,0)],'endpoints':[('c',0),('d',0)]}]
    pins={('a',0):(0,0,0),('b',0):(10,0,0),('c',0):(5,-5,0),('d',0):(5,5,0)}
    declaration=[{'connection_a':'a','connection_b':'b','connected':False}]
    assert validate_routes(routes,pins,declaration)==[]
    routes[1]['points']=[(5,0,0),(15,0,0)]
    pins.update({('c',0):(5,0,0),('d',0):(15,0,0)})
    assert validate_routes(routes,pins,declaration) # declaration cannot legalize overlap or pin touching

def test_geometrically_matching_line_without_native_relations_is_partial():
    plan={'pages':[{'id':'p','number':'1','symbols':[{'id':'s1','name':'-X1','x_mm':0,'y_mm':0,'pins':[{'id':'p','index':0}]},{'id':'s2','name':'-X2','x_mm':10,'y_mm':0,'pins':[{'id':'p','index':0}]}]}],
          'connections':[{'id':'e','from':{'symbol_id':'s1','pin_id':'p'},'to':{'symbol_id':'s2','pin_id':'p'}}]}
    symbols=[{'handle':1,'name':'-X1','position_mm':[0,0,0],'rotation':0,'pins':[{'name':'1'}]},
             {'handle':2,'name':'-X2','position_mm':[10,0,0],'rotation':0,'pins':[{'name':'1'}]}]
    snap={'capture_scope':'single-open-document','pages':[{'number':'1','symbols':symbols,'lines':[{'electrical':True,'points_mm':[[0,0,0],[10,0,0]]}]}],
          'native_lists':{'terminals':{'status':'PASS','rows':[]},'cables':{'status':'PASS','rows':[]}}}
    r=compare_intent(plan,snap);assert r['status']=='PARTIAL' and not r['native_connectivity_verified']
    row=[{'datatype':4,'symbol':symbols[0],'pin_index':0},{'datatype':0,'symbol':symbols[1],'pin_index':0}]
    snap['native_lists']['terminals']['rows']=[row]
    r=compare_intent(plan,snap);assert r['status']=='PASS' and r['proven_native_edges']==1
    snap['native_lists']['terminals']['rows'].append([{'datatype':4,'symbol':symbols[0],'pin_index':0},{'datatype':0,'symbol':{'handle':99},'pin_index':0}])
    assert compare_intent(plan,snap)['status']=='FAIL'
