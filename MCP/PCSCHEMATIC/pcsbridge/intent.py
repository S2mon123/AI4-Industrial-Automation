"""Electrical intent validation, independent of native geometry counts and transport."""
from collections import defaultdict

SCHEMA='pcs-electrical-intent-1'

def validate_intent(plan):
    errors=[];blocked=[];pages={};symbols={};devices={};pins={};nets={};edges={};junctions={};used=defaultdict(set)
    def error(code,**data):errors.append({'code':code,**data})
    def rows(obj,key,limit):
        value=obj.get(key,[])
        if not isinstance(value,list) or len(value)>limit:error('ARRAY_OR_LIMIT_INVALID',field=key);return []
        return value
    def unique(target,obj,kind):
        if not isinstance(obj,dict) or not isinstance(obj.get('id'),str) or not 1<=len(obj['id'])<=120:
            error('ID_REQUIRED',kind=kind);return False
        if obj['id'] in target:error('DUPLICATE_ID',kind=kind,id=obj['id']);return False
        target[obj['id']]=obj;return True
    def keys(obj,allowed,kind):
        unknown=set(obj)-set(allowed)
        if unknown:error('UNSUPPORTED_SEMANTIC_FIELDS',kind=kind,fields=sorted(unknown))
    tags={}
    for device in rows(plan,'devices',1000):
        if not unique(devices,device,'device'):continue
        keys(device,('id','tag'),'device')
        tag=device.get('tag')
        if not isinstance(tag,str) or not tag:error('DEVICE_TAG_REQUIRED',device=device['id']);continue
        if tag in tags:error('DUPLICATE_DEVICE_TAG',tag=tag,devices=[tags[tag],device['id']])
        tags[tag]=device['id']
    for page in rows(plan,'pages',100):
        if not unique(pages,page,'page'):continue
        for symbol in rows(page,'symbols',1000):
            if not unique(symbols,symbol,'symbol'):continue
            device=devices.get(symbol.get('device_id'))
            if not device:error('DEVICE_UNRESOLVED',symbol=symbol['id'])
            elif symbol.get('name')!=device.get('tag'):error('DEVICE_TAG_MISMATCH',symbol=symbol['id'])
            symbol_pins={};indexes=set()
            for pin in rows(symbol,'pins',2048):
                if not unique(symbol_pins,pin,'pin'):continue
                keys(pin,('id','index','expected_name','required'),'pin')
                if type(pin.get('index')) is not int or not 0<=pin['index']<2048:error('PIN_INDEX_INVALID',symbol=symbol['id'],pin=pin['id']);continue
                if pin['index'] in indexes:error('AMBIGUOUS_PIN_INDEX',symbol=symbol['id'],index=pin['index'])
                indexes.add(pin['index'])
                if type(pin.get('required',False)) is not bool:error('PIN_REQUIRED_INVALID',symbol=symbol['id'],pin=pin['id'])
                if 'expected_name' in pin and (not isinstance(pin['expected_name'],str) or len(pin['expected_name'])>80):error('PIN_NAME_INVALID',symbol=symbol['id'],pin=pin['id'])
                pins[(symbol['id'],pin['id'])]={'spec':pin,'page':page['id'],'symbol':symbol['id']}
    for net in rows(plan,'nets',5000):
        if unique(nets,net,'net'):keys(net,('id',),'net')
    numbers=[p.get('number') for p in pages.values()]
    if len(set(numbers))!=len(numbers):error('AMBIGUOUS_PAGE_NUMBER')
    for junction in rows(plan,'junctions',2000):
        if unique(junctions,junction,'junction'):
            keys(junction,('id','net_id','page_id','x_mm','y_mm'),'junction')
            if junction.get('net_id') not in nets:error('NET_UNRESOLVED',junction=junction['id'])
    if junctions:blocked.append({'capability':'native-explicit-junction','status':'BLOCKED','reason':'V17 junction creation/readback has not been independently verified.'})
    def endpoint(value,edge):
        if not isinstance(value,dict):error('ENDPOINT_REQUIRED',connection=edge);return None
        if set(value)=={'symbol_id','pin_id'}:
            if not all(isinstance(v,str) for v in value.values()):error('ENDPOINT_INVALID',connection=edge);return None
            key=(value['symbol_id'],value['pin_id'])
            if key not in pins:error('PIN_UNRESOLVED',connection=edge,endpoint=value);return None
            return ('pin',*key)
        if set(value)=={'junction_id'} and value['junction_id'] in junctions:return ('junction',value['junction_id'])
        error('ENDPOINT_INVALID',connection=edge,endpoint=value);return None
    canonical_edges=set();net_edges=defaultdict(list);signal_names=set()
    for connection in rows(plan,'connections',5000):
        if not unique(edges,connection,'connection'):continue
        keys(connection,('id','net_id','from','to','via_mm','via_reference'),'connection')
        cid=connection['id'];net=connection.get('net_id')
        if net not in nets:error('NET_UNRESOLVED',connection=cid);continue
        import math
        via=connection.get('via_mm',[])
        if not isinstance(via,list) or len(via)>1000 or any(not isinstance(p,list) or len(p)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>10000 for x in p) for p in via):error('ROUTE_POINT_INVALID',connection=cid)
        a=endpoint(connection.get('from'),cid);b=endpoint(connection.get('to'),cid)
        if not a or not b:continue
        if a==b:error('SELF_CONNECTION',connection=cid)
        identity=tuple(sorted((a,b)))
        if identity in canonical_edges:error('DUPLICATE_CONNECTION',connection=cid)
        canonical_edges.add(identity);net_edges[net].append((a,b))
        for end in (a,b):used[end].add(net)
        cross_page=a[0]=='pin' and b[0]=='pin' and pins[a[1:]]['page']!=pins[b[1:]]['page']
        reference=connection.get('via_reference')
        if cross_page and reference is None:
            blocked.append({'capability':'native-cross-page-reference','connection':cid,'status':'BLOCKED','reason':'Cross-page authoring requires an explicit verified terminal/signal pair.'})
        if reference is not None:
            if not isinstance(reference,dict):error('SIGNAL_REFERENCE_INVALID',connection=cid);continue
            keys(reference,('file','signal_name','from_mm','to_mm','from_via_mm','to_via_mm','from_name_text','to_name_text'),'signal-reference')
            import re
            name=reference.get('signal_name')
            if not isinstance(name,str) or not re.fullmatch(r'EA_[A-Za-z0-9_]{1,70}',name):error('SIGNAL_NAME_INVALID',connection=cid)
            elif name.casefold() in signal_names:error('SIGNAL_NAME_REUSED',connection=cid)
            else:signal_names.add(name.casefold())
            if not isinstance(reference.get('file'),str):error('SIGNAL_FILE_REQUIRED',connection=cid)
            for field in ('from_mm','to_mm'):
                point=reference.get(field)
                if not isinstance(point,list) or len(point)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>10000 for x in point):error('SIGNAL_POSITION_INVALID',connection=cid)
            for side in ('from','to'):
                points=reference.get(side+'_via_mm',[])
                if not isinstance(points,list) or len(points)>1000 or any(not isinstance(p,list) or len(p)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>10000 for x in p) for p in points):error('SIGNAL_ROUTE_POINT_INVALID',connection=cid)
                if side+'_name_text' in reference:
                    from .text_layout import validate
                    validate(reference[side+'_name_text'])
            if not cross_page:error('SIGNAL_REQUIRES_TWO_PAGES',connection=cid)
            if via:error('SIGNAL_ROUTE_UNSUPPORTED',connection=cid)
            if cross_page and (pins[a[1:]]['spec']['index']!=3 or pins[b[1:]]['spec']['index']!=4):error('SIGNAL_TERMINAL_PORT_UNVERIFIED',connection=cid)
    for end,names in used.items():
        if len(names)>1:error('PIN_OR_JUNCTION_IN_MULTIPLE_NETS',endpoint=list(end),nets=sorted(names))
    for key,pin in pins.items():
        if pin['spec'].get('required',False) and ('pin',*key) not in used:error('REQUIRED_PIN_DANGLING',symbol=key[0],pin=key[1])
    for net,edge_rows in net_edges.items():
        adjacency=defaultdict(set)
        for a,b in edge_rows:adjacency[a].add(b);adjacency[b].add(a)
        if adjacency:
            todo=[next(iter(adjacency))];seen=set()
            while todo:
                item=todo.pop()
                if item in seen:continue
                seen.add(item);todo.extend(adjacency[item]-seen)
            if len(seen)!=len(adjacency):error('DISCONNECTED_NET',net=net)
    for net in nets:
        if not net_edges[net]:error('EMPTY_NET',net=net)
    for crossover in rows(plan,'crossovers',2000):
        if not isinstance(crossover,dict) or crossover.get('connection_a') not in edges or crossover.get('connection_b') not in edges:
            error('CROSSOVER_UNRESOLVED');continue
        if crossover.get('connected') is not False:error('JUNCTION_MUST_BE_EXPLICIT')
        keys(crossover,('id','connection_a','connection_b','connected'),'crossover')
        if crossover.get('connection_a')==crossover.get('connection_b'):error('CROSSOVER_REQUIRES_DISTINCT_CONNECTIONS')
    return {'schema':SCHEMA,'valid':not errors,'errors':errors,'blocked_capabilities':blocked,
            'status':'FAIL' if errors else 'BLOCKED' if blocked else 'VALID',
            'counts':{'pages':len(pages),'devices':len(devices),'symbols':len(symbols),'pins':len(pins),'nets':len(nets),'connections':len(edges)},
            'native_read_this_call':False,'native_connectivity_verified':False}
