"""Hash-bound V17 native electrical review with honest measurement evidence."""
import hashlib,json,math
from .errors import BridgeError

def validate(spec):
    if not isinstance(spec,dict) or not {'schema','source','source_sha256','connections'}<=set(spec) or set(spec)-{'schema','source','source_sha256','connections','isolated_pairs'} or spec['schema']!='pcs-native-net-review-1':raise BridgeError('INVALID_PLAN','Expected pcs-native-net-review-1 with exact source digest and declared pin pairs.')
    if not isinstance(spec['source'],str) or not isinstance(spec['source_sha256'],str) or len(spec['source_sha256'])!=64:raise BridgeError('INVALID_PLAN','Exact source file and SHA256 are required.')
    rows=spec['connections'];ids=set();pairs=set()
    if not isinstance(rows,list) or not 1<=len(rows)<=5000:raise BridgeError('INVALID_PLAN','Expected 1-5000 declared connections.')
    isolated=spec.get('isolated_pairs',[])
    if not isinstance(isolated,list) or len(isolated)>5000:raise BridgeError('INVALID_PLAN','At most 5000 explicit must-remain-separate pin pairs are accepted.')
    rows=rows+isolated
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'id','from','to'} or not isinstance(row['id'],str) or not 1<=len(row['id'])<=120 or row['id'] in ids:raise BridgeError('INVALID_PLAN','Connection IDs must be unique bounded text.')
        ids.add(row['id']);keys=[]
        for side in ('from','to'):
            endpoint=row[side]
            if not isinstance(endpoint,dict) or set(endpoint)!={'page','name','position_mm','pin'}:raise BridgeError('INVALID_PLAN','Each endpoint requires page, exact name, position_mm and pin index.')
            if type(endpoint['page']) is not int or not 1<=endpoint['page']<=250 or type(endpoint['pin']) is not int or not 0<=endpoint['pin']<2048 or not isinstance(endpoint['name'],str) or not 1<=len(endpoint['name'])<=160:raise BridgeError('INVALID_PLAN','Invalid endpoint identity.')
            pos=endpoint['position_mm']
            if not isinstance(pos,list) or len(pos)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>10000 for x in pos):raise BridgeError('INVALID_PLAN','Expected finite endpoint coordinates in mm.')
            keys.append((endpoint['page'],endpoint['name'],tuple(pos),endpoint['pin']))
        pair=tuple(sorted(keys))
        if pair[0]==pair[1] or pair in pairs:raise BridgeError('INVALID_PLAN','Duplicate/self connection declaration.')
        pairs.add(pair)
    return {'valid':True,'connections':len(rows),'tier':'offline-declaration-validation','native_verified':False}

def compare(spec,snapshot,guard):
    from .measurements import native_paths
    path,edges,evidence,issues=native_paths(snapshot);bound={};identity_errors=[]
    def key(e):return (e['page'],e['name'],tuple(e['position_mm']),e['pin'])
    def endpoint(e):
        k=key(e)
        if k in bound:return bound[k]
        if e['page']>len(snapshot['pages']):identity_errors.append({'endpoint':e,'code':'PAGE_MISSING'});return None
        matches=[s for s in snapshot['pages'][e['page']-1]['symbols'] if s['name']==e['name'] and s['position_mm'][:2]==e['position_mm']]
        if len(matches)!=1 or e['pin']>=len(matches[0]['pins']):identity_errors.append({'endpoint':e,'code':'NATIVE_ENDPOINT_NOT_UNIQUE'});return None
        pin=matches[0]['pins'][e['pin']]
        if not pin['electrical']:identity_errors.append({'endpoint':e,'code':'ENDPOINT_NOT_ELECTRICAL'});return None
        bound[k]=(matches[0]['handle'],e['pin']);return bound[k]
    results=[];declared=[]
    for row in spec['connections']:
        a,b=endpoint(row['from']),endpoint(row['to']);found=path(a,b) if a and b else None
        if a and b:declared.append((a,b))
        results.append({'id':row['id'],'status':'PASS' if found else 'PARTIAL','native_path':found,'direct_returned_relation':bool(found and len(found['steps'])==1),'evidence_tier':'native-relationship-paths-on-preserved-measurement-copy' if found else 'not-proven','from':row['from'],'to':row['to']})
    # Check every declared endpoint, including those not part of the queried
    # connection, for accidental links between distinct declared wire nets.
    parent={}
    def find(n):
        parent.setdefault(n,n)
        if parent[n]!=n:parent[n]=find(parent[n])
        return parent[n]
    for a,b in declared:parent[find(a)]=find(b)
    endpoints=sorted(set(bound.values()));unexpected=[];negative_count=0
    # Different declared wire fragments are not automatically isolated nets:
    # feed-through terminals may legitimately link them. Report these extra
    # observations for review; fail only an explicit must-remain-separate pair.
    negative_results=[]
    for row in spec.get('isolated_pairs',[]):
        a,b=endpoint(row['from']),endpoint(row['to']);found=path(a,b) if a and b else None
        negative_results.append({'id':row['id'],'status':'FAIL' if found else 'PASS' if a and b else 'PARTIAL','native_path':found})
    negative_count=len(negative_results)
    from collections import defaultdict,Counter
    actual_parent={}
    def actual_find(n):
        actual_parent.setdefault(n,n)
        if actual_parent[n]!=n:actual_parent[n]=actual_find(actual_parent[n])
        return actual_parent[n]
    for a,b in edges:actual_parent[actual_find(a)]=actual_find(b)
    components=defaultdict(list)
    for n in endpoints:components[actual_find(n)].append(n)
    additional_count=0
    for nodes in components.values():
        groups=defaultdict(list)
        for n in nodes:groups[find(n)].append(n)
        additional_count+=(len(nodes)*(len(nodes)-1)-sum(len(v)*(len(v)-1) for v in groups.values()))//2
        buckets=list(groups.values())
        for i,left in enumerate(buckets):
            for right in buckets[i+1:]:
                for a in left:
                    for b in right:
                        if len(unexpected)>=200:break
                        unexpected.append({'from':list(a),'to':list(b),'native_path':path(a,b),'classification':'Additional observed relation between declared wire fragments; not automatically an unintended circuit connection.'})
                    if len(unexpected)>=200:break
                if len(unexpected)>=200:break
            if len(unexpected)>=200:break
    preservation=all(guard.get(k) is True for k in ('source_file_unchanged','original_symbols_preserved','original_stroke_unions_preserved','original_texts_preserved','stored_design_geometry_and_styles_preserved'))
    proven=sum(r['status']=='PASS' for r in results)
    status='FAIL' if identity_errors or any(r['status']=='FAIL' for r in negative_results) or not preservation else 'PARTIAL' if proven<len(results) or issues or not negative_results or any(r['status']=='PARTIAL' for r in negative_results) else 'PASS'
    return {'status':status,'full_native_connectivity_verified':status=='PASS','declared_connections_verified':proven==len(results) and preservation and not identity_errors and not issues,'tier':'fresh-V17-measurement-copy-native-relations-and-reciprocal-signal-references','source_sha256':spec['source_sha256'],'expected_connections':len(results),'proven_connections':proven,'unproven_connections':len(results)-proven,'direct_observed_pairs':sum(r['direct_returned_relation'] for r in results),'connections':results,'negative_cross_net_pairs_checked':negative_count,'explicit_isolation_results':negative_results,'negative_scope_status':'NOT RUN: no explicit isolation declarations' if not negative_results else 'Declared pairs only','additional_observed_paths_count':additional_count,'additional_observed_paths_sample':unexpected,'additional_paths_sample_truncated':additional_count>len(unexpected),'unexpected_native_paths':[r for r in negative_results if r['status']=='FAIL'],'endpoint_identity_errors':identity_errors,'native_evidence':evidence,'native_coverage_issues':issues,'preservation':guard,'measurement_copy_not_deliverable':True,'scope':'Verification covers declared positive and explicit must-remain-separate pairs, not automatically isolated components inferred from incomplete wire fragments. Circuit ratings, protective function, procurement quantities, commissioning and field safety are outside this check.'}

def prepare(adapter,source,spec,folder):
    from .measurements import instrument
    validate(spec)
    if hashlib.sha256(source.read_bytes()).hexdigest()!=spec['source_sha256']:raise BridgeError('STALE_SOURCE','Source PRO differs from net review declaration.')
    _,snapshot,guard=instrument(adapter,source,folder/'measurement-copy.pro',folder,observe_signals=False)
    required=('source_file_unchanged','original_symbols_preserved','original_stroke_unions_preserved','original_texts_preserved','stored_design_geometry_and_styles_preserved')
    if not all(guard[k] for k in required):return {'status':'FAIL','preservation':guard}
    stage={name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in ('measurement-copy.pro','measurement-before-snapshot.json','measurement-active-snapshot.json','measurement-preservation.json')}
    (folder/'net-review-stage.json').write_text(json.dumps(stage,indent=2),'utf8')
    return {'status':'PASS','stage_sha256':hashlib.sha256((folder/'net-review-stage.json').read_bytes()).hexdigest(),'stage_scope':'Preserved native measurement stage only; no complete connectivity result yet.'}

def restore_stage(adapter,source,spec,folder,artifacts):
    import shutil
    from pathlib import Path
    from .measurements import preservation_guard,PREFIX
    expected={'measurement-copy.pro','measurement-before-snapshot.json','measurement-active-snapshot.json'}
    if set(artifacts)!=expected:raise BridgeError('INVALID_PLAN','Recovery requires exact measurement and two capture artifacts.')
    for name,file in artifacts.items():shutil.copyfile(file,folder/name)
    target=folder/'measurement-copy.pro';before=json.loads((folder/'measurement-before-snapshot.json').read_text('utf8'));active=json.loads((folder/'measurement-active-snapshot.json').read_text('utf8'))
    if before['sha256']!=spec['source_sha256'] or hashlib.sha256(source.read_bytes()).hexdigest()!=spec['source_sha256'] or hashlib.sha256(target.read_bytes()).hexdigest()!=active['sha256']:raise BridgeError('STALE_SOURCE','Recovery capture is not bound to the exact original and measurement PRO.')
    placements=[s for p in active['pages'] for s in p['symbols'] if s['name'].startswith(PREFIX)]
    guard=preservation_guard(source,before,active,target,placements,[{'status':'UNKNOWN','reason':'Recovered checkpoint; skipped-probe enumeration was not persisted by the interrupted invocation. Unproven paths cannot be promoted.'}])
    guard['recovery']='Hash-bound existing native before/active captures; only the final signal/list phase will read the native application in this invocation.'
    (folder/'measurement-preservation.json').write_text(json.dumps(guard,ensure_ascii=False,indent=2),'utf8')
    if not all(guard[k] for k in ('source_file_unchanged','original_symbols_preserved','original_stroke_unions_preserved','original_texts_preserved','stored_design_geometry_and_styles_preserved')):return {'status':'FAIL','preservation':guard}
    stage={name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in (*expected,'measurement-preservation.json')}
    (folder/'net-review-stage.json').write_text(json.dumps(stage,indent=2),'utf8')
    return {'status':'PASS','stage_sha256':hashlib.sha256((folder/'net-review-stage.json').read_bytes()).hexdigest(),'native_read_this_phase':False,'stage_scope':'Recovered intermediate captures only; final native phase still required.'}

def finish(adapter,source,spec,folder,stage_sha256):
    from .measurements import signal_observations
    stage_file=folder/'net-review-stage.json'
    if hashlib.sha256(stage_file.read_bytes()).hexdigest()!=stage_sha256:raise BridgeError('STALE_SOURCE','Native review stage manifest changed.')
    stage=json.loads(stage_file.read_text('utf8'))
    expected={'measurement-copy.pro','measurement-before-snapshot.json','measurement-active-snapshot.json','measurement-preservation.json'}
    if set(stage)!=expected:raise BridgeError('INVALID_PLAN','Unsupported native measurement checkpoint.')
    for name,digest in stage.items():
        if hashlib.sha256((folder/name).read_bytes()).hexdigest()!=digest:raise BridgeError('STALE_SOURCE','Native review intermediate capture changed.')
    snapshot=json.loads((folder/'measurement-active-snapshot.json').read_text('utf8'));guard=json.loads((folder/'measurement-preservation.json').read_text('utf8'));target=folder/'measurement-copy.pro'
    if hashlib.sha256(source.read_bytes()).hexdigest()!=spec['source_sha256'] or snapshot['sha256']!=stage['measurement-copy.pro']:raise BridgeError('STALE_SOURCE','Native source or active capture differs from checkpoint.')
    extra,phase_guard=signal_observations(adapter,target,snapshot,folder);snapshot['measurement_extra_edges']=extra;guard['signal_observation_phase']=phase_guard
    (folder/'measurement-native-snapshot.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),'utf8');(folder/'measurement-preservation-final.json').write_text(json.dumps(guard,ensure_ascii=False,indent=2),'utf8')
    result=compare(spec,snapshot,guard);(folder/'native-net-review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
    return {'status':result['status'],'summary':{k:result[k] for k in ('full_native_connectivity_verified','expected_connections','proven_connections','unproven_connections','direct_observed_pairs','negative_cross_net_pairs_checked')},'report':str(folder/'native-net-review.json'),'preservation':guard,'unproven_ids':[r['id'] for r in result['connections'] if r['status']!='PASS'],'unexpected_native_paths_count':len(result['unexpected_native_paths'])}
