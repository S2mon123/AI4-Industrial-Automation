"""Native relationship paths in a disposable, geometry-preserving probe copy.

Only vendor GetDataSymbol relations form graph edges. Coordinates choose safe
measurement positions and bind identities; they never establish connectivity.
"""
import hashlib,json,math,shutil,re
from pathlib import Path
from collections import defaultdict,deque
from .errors import BridgeError
from .graphics import stroke_union
from .native import items,invoke_out

PREFIX='-__EA_PCS17_VERIFY_'

def stored_design_records(raw):
    from .offline import decode,TOKEN
    from .reference_texts import geometry_records
    from collections import Counter
    lines=decode(raw).splitlines();filtered=[];skip_library=False;skip_instance=False;page=None;texts=[]
    for line in lines:
        fields=[m.group()[1:-1] if m.group()[:1] in ('\"',"'") else m.group() for m in TOKEN.finditer(line)] if line.startswith('.') else []
        tag=fields[0] if fields else ''
        if tag=='.PCsCADSymbol':skip_library=Path(fields[1]).name.casefold()=='measurement-terminal.sym';skip_instance=False
        elif tag=='.PageNo':skip_library=False;skip_instance=False;page=fields[1]
        elif tag=='.com':skip_instance=Path(fields[1]).name.casefold()=='measurement-terminal.sym'
        if skip_library or skip_instance:
            if skip_instance and tag=='.end':skip_instance=False
            continue
        derived_state=tag in ('.SignalRef','.Name','.Typ','.Art','.Func','.PinName','.PinFunc','.PinLab','.PinDes')
        # V17 PLC reference views persist empty SingleRef values and regenerate
        # exactly bit16 after list computation (observed 2 -> 18 in IR1).
        # Explicit/user-authored SingleRef values are outside this exception.
        empty_single_ref=tag=='.SingleRef' and len(fields)>1 and fields[1]==''
        if (derived_state or empty_single_ref) and len(fields)>11:
            # V17 regenerates bit 16 in stored derived symbol-text state after
            # list computation. Its meaning is not treated as an electrical
            # edge. Compare value, position, font, rotation and all other bits
            # exactly; actual reciprocal values are checked independently.
            tokens=list(TOKEN.finditer(line));token=tokens[11]
            line=line[:token.start()]+str(int(fields[11])&~16)+line[token.end():]
        filtered.append(line)
        if tag in ('.Text','.Field','.Title'):texts.append(json.dumps([page,fields],ensure_ascii=False))
    return geometry_records(('\n'.join(filtered)).encode('utf8')),Counter(texts)

def strip_identity(value):
    if isinstance(value,dict):return {k:strip_identity(v) for k,v in value.items() if k not in ('handle','point_handles','source_function_id','scale_factor','layer_index','is_h_mirrored','is_v_mirrored')}
    if isinstance(value,list):return [strip_identity(v) for v in value]
    return value

def symbol_signature(snapshot,exclude_probes=False):
    rows=[]
    for p in snapshot['pages']:
        for s in p['symbols']:
            if exclude_probes and s['name'].startswith(PREFIX):continue
            rows.append((p['number'],json.dumps(strip_identity(s),sort_keys=True,ensure_ascii=False)))
    return sorted(rows)

def line_signature(snapshot):
    result=[]
    for p in snapshot['pages']:
        for electrical in (False,True):
            lines=[l['points_mm'] for l in p['lines'] if l['electrical']==electrical]
            if any(any(len(point)>2 and point[2]!=0 for point in line) for line in lines):raise BridgeError('MEASUREMENT_UNSUPPORTED','Nonzero Z is outside the verified probe profile.')
            result.append((p['number'],electrical,stroke_union(lines)))
    return result

def distance_to_segment(point,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    if dx==dy==0:return math.dist(point,a)
    t=max(0,min(1,((point[0]-a[0])*dx+(point[1]-a[1])*dy)/(dx*dx+dy*dy)))
    return math.hypot(point[0]-a[0]-t*dx,point[1]-a[1]-t*dy)

def safe_position(points,other_segments,blocked_points,leaf_offsets=None):
    candidates=[]
    for a,b in zip(points,points[1:]):
        if (a[0]!=b[0] and a[1]!=b[1]) or math.dist(a[:2],b[:2])<1.5:continue
        candidates.append((math.dist(a[:2],b[:2]),a,b))
    for _,a,b in sorted(candidates,reverse=True):
        for t in (.5,.333,.667,.25,.75,.2,.8):
            p=(round(a[0]+t*(b[0]-a[0]),3),round(a[1]+t*(b[1]-a[1]),3))
            if leaf_offsets is not None:
                offsets=leaf_offsets if a[0]==b[0] else [(-y,x) for x,y in leaf_offsets]
                auxiliaries=[(round(p[0]+x,3),round(p[1]+y,3)) for x,y in offsets]
                if min(math.dist(p,y[:2]) for y in (a,b))<.5:continue
                if any(math.dist(x,y[:2])<.5 for x in [p,*auxiliaries] for y in blocked_points):continue
                if any(distance_to_segment(p,c[:2],d[:2])<.5 for c,d in other_segments):continue
                if any(distance_to_segment(x,c[:2],d[:2])<.5 for x in auxiliaries for c,d in [*other_segments,(a,b)]):continue
                return {'position_mm':p,'rotation':0 if a[0]==b[0] else 900,'expected_auxiliary_ports_mm':auxiliaries}
            # A 10%-scale standard terminal has a 0.25 mm port separation.
            q=(p[0],round(p[1]+.25,3)) if a[0]==b[0] else (round(p[0]-.25,3),p[1])
            if distance_to_segment(q,a[:2],b[:2])>.001:continue
            if min(math.dist(x,y[:2]) for x in (p,q) for y in (a,b))<.5:continue
            if any(math.dist(x,y[:2])<.5 for x in (p,q) for y in blocked_points):continue
            if any(distance_to_segment(x,c[:2],d[:2])<.5 for x in (p,q) for c,d in other_segments):continue
            return {'position_mm':p,'rotation':0 if a[0]==b[0] else 900,'expected_ports_mm':[p,q]}
    return None

def native_paths(snapshot):
    from .topology import relational_edges
    edges,evidence,issues=relational_edges(snapshot);graph=defaultdict(set);index=defaultdict(list)
    for row in snapshot.get('measurement_extra_edges',[]):
        edge=tuple(sorted(tuple(x) for x in row['edge']));edges.add(edge);evidence.append(row)
    for a,b in edges:graph[a].add(b);graph[b].add(a)
    for i,item in enumerate(evidence):index[tuple(sorted(tuple(x) for x in item['edge']))].append(i)
    def path(start,end):
        previous={start:None};queue=deque([start])
        while queue and end not in previous:
            node=queue.popleft()
            for other in sorted(graph[node]):
                if other not in previous:previous[other]=node;queue.append(other)
        if end not in previous:return None
        result=[];node=end
        while node is not None:result.append(node);node=previous[node]
        result.reverse()
        return {'nodes':[list(x) for x in result],'steps':[{'from':list(a),'to':list(b),'native_evidence_indexes':index[tuple(sorted((a,b)))]} for a,b in zip(result,result[1:])]}
    return path,edges,evidence,issues

def observation_key(page,symbol):
    source=symbol.get('source_function_id')
    return (page['number'],'source:'+source) if source else (page['number'],symbol['name'],tuple(symbol['position_mm']),symbol['rotation'])

def signal_observations(adapter,target,active,folder):
    """Observe local wires after removing only virtual signal roles in a copy.

    Removing one-pin portals cannot author a physical wire or join. Restore-free
    SaveAs writes a separate phase file; the active-phase project stays intact.
    Native reciprocal reference values provide separate virtual-link evidence.
    """
    selected={(p['number'],s['name'],tuple(s['position_mm'])) for p in active['pages'] for s in p['symbols'] if s['symbol_type']==10 and s['with_reference'] and len(s['pins'])==1 and s['pins'][0]['electrical']}
    if not selected:return [],{'signal_portals':0,'pure_role_removal':True,'strokes_preserved':True,'reference_ambiguities':[]}
    phase=folder/'measurement-local-without-signal-portals.pro';doc=adapter._open(target)
    try:
        for p in items(doc.Drawing.Pages,250):
            for s in items(p.Symbols,5000):
                if int(s.SymbolType1)!=10:continue
                if (str(p.PageNumber),str(s.FullName),tuple(invoke_out(s,'GetPosition',[3]*3)[i]/1000 for i in range(3))) not in selected:continue
                s.SymbolType1=14
        doc.Saved=False;doc.SaveAs(str(phase))
    finally:doc.Close(False,'')
    from .signal_phase import phase_records,capture_phase
    stored_selected={(p,round(pos[0]*1000),round(pos[1]*1000)) for p,_,pos in selected}
    if phase_records(target.read_bytes(),stored_selected)!=phase_records(phase.read_bytes(),stored_selected):raise BridgeError('MEASUREMENT_PHASE_CHANGED_DESIGN','Signal phase changed stored content outside its declared signal roles and native view/cache state.')
    local=capture_phase(adapter,phase,active,selected)
    a={observation_key(p,s):s for p in active['pages'] for s in p['symbols']};b={observation_key(p,s):s for p in local['pages'] for s in p['symbols']}
    pure=set(a)==set(b)
    handle_map={};differences=[]
    for key,s in a.items():
        other=b.get(key)
        if not other:continue
        expected=strip_identity(s);actual=strip_identity(other)
        if (key[0],s['name'],tuple(s['position_mm'])) in selected:
            expected['symbol_type']=14;expected['reference_text_layout']=None;expected['with_reference']=False
        if expected!=actual:pure=False;differences.append({'identity':str(key),'code':'UNEXPECTED_SUPPRESSED_PHASE_CHANGE'})
        handle_map[other['handle']]=s['handle']
    strokes=line_signature(active)==line_signature(local)
    (folder/'measurement-signal-suppressed-snapshot.json').write_text(json.dumps(local,ensure_ascii=False,indent=2),'utf8')
    if not pure or not strokes:raise BridgeError('MEASUREMENT_PHASE_CHANGED_DESIGN','Signal query phase changed more than its declared signal roles.',details={'differences':differences[:10],'strokes_preserved':strokes})
    from .topology import relational_edges
    edges,evidence,issues=relational_edges(local);extra=[]
    for e in evidence:
        mapped=[[handle_map[x[0]],x[1]] for x in e['edge']]
        extra.append({**e,'edge':mapped,'observation_phase':'native-lists-with-only-signal-portals-suppressed','source_snapshot':'measurement-signal-suppressed-snapshot.json'})
    signals=[(p,s) for p in active['pages'] for s in p['symbols'] if (p['number'],s['name'],tuple(s['position_mm'])) in selected]
    def targets(symbol):return set(re.findall(r'/(\d+)\.[^,\s]+',symbol.get('reference_text_layout',{}).get('value','') if symbol.get('reference_text_layout') else ''))
    ambiguities=[];seen=set()
    for page,s in signals:
        for target_page in sorted(targets(s)):
            candidates=[(p,t) for p,t in signals if p['number']==target_page and t['name']==s['name'] and t['handle']!=s['handle']]
            if len(candidates)!=1:ambiguities.append({'source':s['handle'],'target_page':target_page,'code':'NATIVE_REFERENCE_TARGET_NOT_UNIQUE'});continue
            p,t=candidates[0];reverse=[v for pp,v in signals if pp['number']==page['number'] and v['name']==t['name'] and v['handle']!=t['handle']]
            if page['number'] not in targets(t) or len(reverse)!=1 or reverse[0]['handle']!=s['handle']:
                ambiguities.append({'source':s['handle'],'target':t['handle'],'code':'NATIVE_REFERENCE_NOT_UNAMBIGUOUS_AND_RECIPROCAL'});continue
            edge=tuple(sorted(((s['handle'],0),(t['handle'],0))))
            if edge in seen:continue
            seen.add(edge);extra.append({'edge':[list(v) for v in edge],'observation_phase':'native-reciprocal-electrical-signal-references','source_page':page['number'],'target_page':p['number'],'source_reference_value':s['reference_text_layout']['value'],'target_reference_value':t['reference_text_layout']['value'],'native_signal_type':10,'both_pins_electrical':True,'same_name_alone_is_not_proof':True})
    return extra,{'signal_portals':len(signals),'pure_role_removal':pure,'strokes_preserved':strokes,'reference_ambiguities':ambiguities,'native_list_issues':issues,'reciprocal_native_reference_links':len(seen),'scope':'Local observations and native reciprocal signal references are separately identified. Original source and active-phase copy unchanged.'}

def preservation_guard(source,before,after,target,placements,skipped):
    a=stored_design_records(source.read_bytes());b=stored_design_records(target.read_bytes())
    return {'source_file_unchanged':hashlib.sha256(source.read_bytes()).hexdigest()==before['sha256'],'original_symbols_preserved':symbol_signature(before)==symbol_signature(after,True),'original_stroke_unions_preserved':line_signature(before)==line_signature(after),'original_texts_preserved':a[1]==b[1],'stored_design_geometry_and_styles_preserved':a[0]==b[0],'source_sha256':before['sha256'],'temporary_native_terminals':len(placements),'electrical_lines_with_no_safe_probe':skipped,'baseline_tier':'fresh focused native capture before instrumentation and exact stored geometry/text/style records','after_tier':'fresh saved/reopened focused native capture with vendor-generated lists','no_new_electrical_lines_authored':True,'no_internal_pin_conduction_inferred':True,'stored_reference_state_normalization':'Only regenerated bit 16 of derived symbol/pin/reference text state, including empty stored SingleRef caches; nonempty SingleRef values are never normalized; page texts, values, coordinates, font, rotation, visibility bit 128 and all other bits remain compared. The original delivered PRO bytes are unchanged. No connection is established by this normalization.'}

def instrument(adapter,source,target,folder,baseline=None,observe_signals=True):
    import pythoncom
    adapter.connect();adapter.cfg.writable()
    if adapter.cfg.expected_major!=17:raise BridgeError('VERSION_UNVERIFIED','Native terminal measurements support V17 only.')
    data=source.read_bytes();digest=hashlib.sha256(data).hexdigest()
    if baseline is not None and baseline.get('sha256')!=digest:raise BridgeError('STALE_SOURCE','Baseline native snapshot does not bind this exact project.')
    if target.exists():raise BridgeError('EXISTS','Measurement output already exists.')
    from .electrical_capture import capture as capture_electrical
    before=capture_electrical(adapter,source,False)
    (folder/'measurement-before-snapshot.json').write_text(json.dumps(before,ensure_ascii=False,indent=2),'utf8')
    stored_before=stored_design_records(data)
    shutil.copyfile(source,target);doc=adapter._open(target);placements=[];skipped=[]
    try:
        if any(s['name'].startswith(PREFIX) for p in before['pages'] for s in p['symbols']):raise BridgeError('MEASUREMENT_PREFIX_CONFLICT','Source already contains reserved measurement identities.')
        vendor=adapter.cfg.executable.parent/'SYMBOL/MISC/P_TERM.SYM';asset_hash=hashlib.sha256(vendor.read_bytes()).hexdigest();private_symbol=folder/'measurement-terminal.sym';private_symbol.write_bytes(vendor.read_bytes())
        lib=adapter._load_library(doc,private_symbol)
        if int(lib.Connections.Count)!=5:raise BridgeError('MEASUREMENT_LIBRARY_CHANGED','Expected the reviewed five-port V17 P_TERM measurement source.')
        # Only one physical port touches a design wire. The other native ports
        # remain isolated off-wire, so no terminal internal short can manufacture
        # a new design connection. Only this new private loaded library is edited.
        auxiliary_offsets=[]
        for i,c in enumerate(items(lib.Connections)):
            if i==3:c.SetPosition(0,0,0)
            else:c.SetPosition((10+2*i)*1000,-10000,0);auxiliary_offsets.append(((10+2*i)*.1,-1.0))
        for pi,page in enumerate(items(doc.Drawing.Pages,250)):
            doc.ActivePage=page
            original_lines=items(page.Lines,10000);electrical=[]
            for li,line in enumerate(original_lines):
                if not bool(line.IsElectrical):continue
                points=[[v/1000 for v in invoke_out(pt,'GetPosition',[pythoncom.VT_I4]*3)] for pt in items(line.Points,1000)]
                electrical.append((li,line,points))
            pins=[pin['position_mm'] for s in before['pages'][pi]['symbols'] for pin in s['pins'] if pin['electrical']]
            blockers=list(pins);added=0
            for li,line,points in electrical:
                others=[(a,b) for index,_,poly in electrical if index!=li for a,b in zip(poly,poly[1:])]
                chosen=safe_position(points,others,blockers,auxiliary_offsets)
                if chosen is None:skipped.append({'page':pi+1,'line_index':li,'reason':'No safe axis-aligned measurement interval; no extra wire or join was introduced.'});continue
                tag=PREFIX+str(pi+1)+'_'+str(li);s=page.Symbols.Add(lib);s.SetPosition(round(chosen['position_mm'][0]*1000),round(chosen['position_mm'][1]*1000),0);s.ScaleFactor=.1;s.Rotation=chosen['rotation'];s.Layer=line.Layer;s.SymbolTexts.NameText.Value=tag;s.WithReference=False
                ports=[list(v/1000 for v in invoke_out(c,'GetPosition',[pythoncom.VT_I4]*3)) for c in items(s.Connections)]
                all_segments=[(a,b) for _,_,poly in electrical for a,b in zip(poly,poly[1:])]
                active_ok=min(distance_to_segment(ports[3][:2],a[:2],b[:2]) for a,b in zip(points,points[1:]))<=.001
                others_isolated=all(distance_to_segment(p[:2],a[:2],b[:2])>=.499 for i,p in enumerate(ports) if i!=3 for a,b in all_segments)
                if int(s.SymbolType1)!=11 or len(ports)!=5 or not active_ok or not others_isolated:raise BridgeError('MEASUREMENT_PLACEMENT_FAILED','Only the selected measurement port may touch an original design wire.')
                placements.append({'page':pi+1,'line_index':li,'name':tag,'ports_mm':ports,'active_port_index':3,'all_other_ports_isolated':True,'stock_symbol_sha256':asset_hash,'private_library_adaptation':'Port 3 is at origin; four auxiliary ports are isolated off every original wire. No design library or symbol was edited.'});blockers.extend(ports);added+=1
            if added:page.JoinConnectionsToCrossingLines();page.CreateJoins()
        doc.Saved=False;doc.SaveAs(str(target))
    finally:doc.Close(False,'')
    after=capture_electrical(adapter,target)
    (folder/'measurement-active-snapshot.json').write_text(json.dumps(after,ensure_ascii=False,indent=2),'utf8')
    guard=preservation_guard(source,before,after,target,placements,skipped)
    if observe_signals:
        extra,phase_guard=signal_observations(adapter,target,after,folder);after['measurement_extra_edges']=extra;guard['signal_observation_phase']=phase_guard
    (folder/'measurement-preservation.json').write_text(json.dumps(guard,ensure_ascii=False,indent=2),'utf8');(folder/'measurement-placements.json').write_text(json.dumps(placements,ensure_ascii=False,indent=2),'utf8');(folder/'measurement-native-snapshot.json').write_text(json.dumps(after,ensure_ascii=False,indent=2),'utf8')
    return before,after,guard
