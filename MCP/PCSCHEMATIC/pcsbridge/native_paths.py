"""Net-path proof using only explicit relations returned by native terminal/cable lists."""
from collections import defaultdict,deque

MODE='native-net-paths-1'
def compare_paths(plan,snapshot,binding,expected,connection_names,differences,actual,evidence,issues):
    from .signals import portals
    membership={};objects={};labels={}
    for page in snapshot.get('pages',[]):
        for symbol in page.get('symbols',[]):
            for i,pin in enumerate(symbol.get('pins',[])):objects[(symbol['handle'],i)]=pin
    for c in plan.get('connections',[]):
        for side in ('from','to'):
            e=c[side];key=binding.get((e['symbol_id'],e['pin_id']))
            if key is not None:membership[key]=c['net_id'];labels[key]=[e['symbol_id'],e['pin_id']]
    page_numbers={p['id']:p['number'] for p in plan['pages']}
    native_pages={p['number']:p for p in snapshot.get('pages',[])}
    for portal in portals(plan):
        page=native_pages.get(page_numbers[portal['page']],{})
        matched=[s for s in page.get('symbols',[]) if s['name']==portal['name'] and s['position_mm'][:2]==[round(v*1000)/1000 for v in portal['position_mm']]]
        if len(matched)!=1 or matched[0].get('symbol_type')!=10 or len(matched[0].get('pins',[]))!=1:
            differences.append({'code':'NATIVE_PATH_PORTAL_UNBOUND','connection':portal['connection'],'side':portal['side']});continue
        key=(matched[0]['handle'],0)
        if key in membership and membership[key]!=portal['net_id']:
            differences.append({'code':'NATIVE_PATH_PORTAL_NET_CONFLICT','connection':portal['connection']})
        membership[key]=portal['net_id'];labels[key]=['_portal',portal['connection'],portal['side']]
    adjacency=defaultdict(set);edge_evidence=defaultdict(list)
    for i,item in enumerate(evidence):edge_evidence[tuple(tuple(p) for p in item['edge'])].append(i)
    for edge in sorted(actual):
        a,b=edge
        if a not in membership or b not in membership:
            differences.append({'code':'UNDECLARED_NATIVE_PATH_ENDPOINT','edge':[list(a),list(b)]});continue
        if membership[a]!=membership[b]:
            differences.append({'code':'CROSS_NET_NATIVE_RELATION','edge':[list(a),list(b)],'nets':[membership[a],membership[b]]});continue
        if not objects.get(a,{}).get('electrical',False) or not objects.get(b,{}).get('electrical',False):
            differences.append({'code':'NON_ELECTRICAL_NATIVE_PATH_ENDPOINT','edge':[list(a),list(b)]});continue
        adjacency[a].add(b);adjacency[b].add(a)
    proved=[];missing=[]
    for edge in sorted(expected):
        a,b=edge;previous={a:None};todo=deque([a])
        while todo and b not in previous:
            node=todo.popleft()
            for nxt in sorted(adjacency[node]):
                if nxt not in previous:previous[nxt]=node;todo.append(nxt)
        if b not in previous:missing.append(connection_names[edge]);continue
        path=[];node=b
        while node is not None:path.append(node);node=previous[node]
        path.reverse();steps=[]
        for first,second in zip(path,path[1:]):
            pair=tuple(sorted((first,second)));steps.append({'edge':[list(first),list(second)],'native_evidence_indices':edge_evidence[pair]})
        proved.append({'connection':connection_names[edge],'net_id':membership.get(a),'native_path':[list(p) for p in path],
                       'stable_path':[labels.get(p,['UNBOUND']) for p in path],'steps':steps})
    differences.extend({'code':'NATIVE_PATH_NOT_PROVEN','connection':cid} for cid in missing)
    severe=any(x['code']!='NATIVE_PATH_NOT_PROVEN' for x in differences)
    status='FAIL' if severe else 'PARTIAL' if missing or issues else 'PASS'
    return {'status':status,'verification_mode':MODE,'native_connectivity_verified':status=='PASS',
            'expected_edges':len(expected),'proven_native_edges':len(proved),'direct_native_edges':len(expected&actual),
            'proven_connections_via_intermediate_nodes':sum(len(x['native_path'])>2 for x in proved),
            'differences':differences,'coverage_issues':issues,'evidence':evidence,'path_evidence':proved,'native_read_this_call':False,
            'scope':'Declared electrical net continuity through explicit native terminal/cable relations. Every intermediate endpoint must be an explicitly declared electrical pin or signal portal in the same net.',
            'not_inferred':['No linkage from equal signal names or coordinates.','No contact, coil, terminal internal connection, or other device internal shorting is inferred.','All path steps refer to actual native evidence row indices.'],
            'geometry_used_for':'Stable native object binding only; never used to add an electrical edge.'}
