"""Bounded page-text positioning on an immutable reference-project copy."""
import collections,copy,hashlib,json,math,shutil
from pathlib import Path
from .errors import BridgeError
from .offline import decode,TOKEN

def validate(plan):
    if not isinstance(plan,dict) or set(plan)!={'source','source_sha256','snapshot','snapshot_sha256','edits'}:raise BridgeError('INVALID_PLAN','Expected hash-bound source/snapshot and page-text edits.')
    edits=plan['edits'];seen=set()
    if not isinstance(edits,list) or not 1<=len(edits)<=200:raise BridgeError('INVALID_PLAN','Expected 1-200 bounded page-text positions.')
    for edit in edits:
        if not isinstance(edit,dict) or set(edit)!={'page','value','x_mm','y_mm'}:raise BridgeError('INVALID_PLAN','Only an exact page/text selector and destination coordinates are accepted.')
        if type(edit['page']) is not int or not 1<=edit['page']<=100 or not isinstance(edit['value'],str) or not 1<=len(edit['value'])<=4000:raise BridgeError('INVALID_PLAN','Invalid page/text selector.')
        if any(type(edit[k]) not in (int,float) or not math.isfinite(edit[k]) or abs(edit[k])>10000 for k in ('x_mm','y_mm')):raise BridgeError('INVALID_PLAN','Text coordinates must be finite bounded mm.')
        key=(edit['page'],edit['value'])
        if key in seen:raise BridgeError('INVALID_PLAN','Duplicate text selector.')
        seen.add(key)

def geometry_records(raw):
    from .graphics import stroke_union
    page=None;context=('project',);rows=[];polylines=collections.defaultdict(list);active=None;points=[]
    tags={'.Point','.arc','.com','.Pagehead','.Name','.Typ','.Art','.Func','.con','.PinName','.PinFunc','.PinLab','.PinDes','.SignalRef','.SingleRef'}
    def finish():
        nonlocal active,points
        if active is not None:polylines[active].append(points)
        active=None;points=[]
    for line in decode(raw).splitlines():
        if not line.startswith('.'):continue
        fields=[m.group()[1:-1] if m.group()[:1] in ('\"',"'") else m.group() for m in TOKEN.finditer(line)]
        if not fields:continue
        if fields[0]=='.PCsCADSymbol':finish();page=None;context=('library',fields[1])
        elif fields[0]=='.PageNo':finish();page=fields[1];context=('page',page)
        elif fields[0]=='.polyline':finish();active=(context,tuple(fields));continue
        elif fields[0]=='.end':finish();continue
        if fields[0]=='.Point' and active is not None:
            if len(fields)>4 and float(fields[4])!=0:raise BridgeError('UNSUPPORTED_GEOMETRY','Page-text formatter requires the existing planar reference geometry.')
            points.append([float(fields[2])/1000,float(fields[3])/1000]);continue
        # The native writer renumbers its serialized connection indexes and
        # omits empty inherited pin-text overrides when it merges duplicate
        # strokes. Actual effective native pin properties/relations are checked
        # independently below; these cache indexes are never connectivity proof.
        if fields[0]=='.con' and len(fields)>6:fields[6]='NATIVE_SERIALIZED_INDEX'
        if fields[0] in ('.PinName','.PinFunc','.PinLab','.PinDes') and fields[1]=='':continue
        if fields[0] in tags or fields[0]=='.Text' and page is None:rows.append(json.dumps([context,fields],ensure_ascii=False,separators=(',',':')))
    finish()
    for key,lines in polylines.items():
        union=stroke_union(lines)
        rows.append(json.dumps([key,sorted((list(k),v) for k,v in union.items())],ensure_ascii=False,separators=(',',':')))
    return collections.Counter(rows)

def physical_signature(snapshot):
    rows=[]
    for page in snapshot['pages']:
        for s in page['symbols']:
            rows.append([page['number'],s['name'],s['position_mm'],s['rotation'],s['symbol_type'],s['component_group'],s['component_position'],s['type'],s['article'],s['state'],s['with_reference'],
                [[p['name'],p['function'],p['electrical'],p['position_mm']] for p in s['pins']]])
    return sorted(json.dumps(row,ensure_ascii=False,separators=(',',':')) for row in rows)

def format_copy(adapter,source,snapshot,edits,target):
    import pythoncom
    from .native import items,invoke_out,symbol_row,text_layout_row
    from .topology import relation_signature
    from .exports import write_lists
    adapter.connect();adapter.cfg.writable();old=json.loads(snapshot.read_text('utf8'));source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
    if old['sha256']!=source_hash:raise BridgeError('STALE_SOURCE','Reference capture does not describe the exact source project.')
    before_geometry=geometry_records(source.read_bytes());shutil.copyfile(source,target);target.chmod(0o600)
    doc=adapter._open(target);checks=[]
    try:
        pages={}
        for edit in edits:
            number=edit['page']
            if number>doc.Drawing.Pages.Count:raise BridgeError('INVALID_PLAN','Text page exceeds source document.')
            if number not in pages:pages[number]=items(doc.Drawing.Pages.Item(number-1).Texts,5000)
            matches=[t for t in pages[number] if str(t.Value)==edit['value']]
            if len(matches)!=1:raise BridgeError('AMBIGUOUS_TEXT','An exact text selector must match once.',details={'page':number,'value':edit['value'],'matches':len(matches)})
            t=matches[0];before=text_layout_row(t);t.SetPosition(round(edit['x_mm']*1000),round(edit['y_mm']*1000),0);checks.append({'edit':edit,'before':before})
        doc.Saved=False;doc.SaveAs(str(target))
    finally:doc.Close(False,'')
    after_geometry=geometry_records(target.read_bytes())
    if before_geometry!=after_geometry:
        raise BridgeError('UNINTENDED_GEOMETRY_CHANGE','Stored symbol, pin, line, arc or library geometry changed during page-text positioning.',details={'missing':list((before_geometry-after_geometry).elements())[:5],'added':list((after_geometry-before_geometry).elements())[:5]})
    doc=adapter._open(target)
    try:
        actual=adapter._inventory(doc,target,False)
        for p,row in zip(items(doc.Drawing.Pages,100),actual['pages']):
            symbols=items(p.Symbols,5000);row['symbols']=[symbol_row(s) for s in symbols];row['texts']=[{'value':str(t.Value)} for t in items(p.Texts,5000)];row['lines']=[]
            row['mechanical_symbols']=[{'handle':int(s.Handle),'scale_factor':float(s.ScaleFactor),'native_library_mechanical':bool(s.LibType.IsMechanical)} for s,rs in zip(symbols,row['symbols']) if any(m['page']==int(row['number']) and m['tag']==rs['name'] and m['position_mm']==rs['position_mm'] for m in old.get('mechanical_representations',[]))]
            for line in items(p.Lines,10000):
                if line.IsElectrical:row['lines'].append({'handle':int(line.Handle),'electrical':True,'points_mm':[[v/1000 for v in invoke_out(pt,'GetPosition',[pythoncom.VT_I4]*3)] for pt in items(line.Points,1000)]})
        for check in checks:
            e=check['edit'];page=doc.Drawing.Pages.Item(e['page']-1);matches=[t for t in items(page.Texts,5000) if str(t.Value)==e['value']]
            if len(matches)!=1:raise BridgeError('READBACK_MISMATCH','Positioned text no longer has one exact match.')
            row=text_layout_row(matches[0]);expected=[round(e['x_mm']*1000)/1000,round(e['y_mm']*1000)/1000,0]
            if row['position_mm']!=expected or any(row[k]!=check['before'][k] for k in ('value','rotation','height_mm','font','origin')):raise BridgeError('READBACK_MISMATCH','Text position or unrequested text style differs after reopening.')
            check['after']=row
        cache={s['handle']:s for p in actual['pages'] for s in p['symbols']};actual['native_lists']=adapter._lists_document(doc,target,cache)['lists'];actual['capture_scope']='single-open-document'
    finally:doc.Close(False,'')
    for key in ('source_expected','stock_symbol_evidence','native_routes','mechanical_representations','reconstruction','connection_verification','catalog_assignments','catalog_pin_conflicts','capture_coverage'):actual[key]=copy.deepcopy(old[key])
    native_pages={int(p['number']):p for p in actual['pages']}
    for item in actual['source_expected'].values():
        matches=[s for s in native_pages[item['page']]['symbols'] if s['name']==item['tag'] and s['position_mm'][:2]==[item['x_mm'],item['y_mm']]]
        if len(matches)!=1:raise BridgeError('READBACK_MISMATCH','Source symbol binding changed during page-text formatting.')
        item['handle']=item['reopened_handle']=matches[0]['handle']
    a,ai=relation_signature(old);b,bi=relation_signature(actual)
    if physical_signature(old)!=physical_signature(actual):raise BridgeError('UNINTENDED_GEOMETRY_CHANGE','Actual native symbol, pin, state, group or catalog properties changed during page-text formatting.')
    if a!=b:raise BridgeError('READBACK_MISMATCH','Observed native relationship signature changed during text formatting.')
    actual['formatting_verification']={'status':'PASS','source_sha256':source_hash,'edits':checks,'stored_styled_stroke_unions_and_effective_pin_properties_unchanged':True,'native_serialization_normalization':'Permits only native stroke merge/split, connection-index renumbering and omitted empty inherited pin-text overrides; effective native symbol/pin properties and observed relationships checked independently.',
        'observed_native_relations_unchanged':True,'relationship_coverage_issues':ai+bi}
    out=target.parent/'native-reference-readback.json';out.write_text(json.dumps(actual,ensure_ascii=False,indent=2),'utf8')
    folder=target.parent/'lists';folder.mkdir();lists=write_lists(folder,{'lists':actual['native_lists'],'tier':'native-generated-lists','source_sha256':actual['sha256']})
    (target.parent/'formatting-verification.json').write_text(json.dumps(actual['formatting_verification'],ensure_ascii=False,indent=2),'utf8')
    return {'status':'PARTIAL','file':str(target),'sha256':actual['sha256'],'reconstruction':actual['reconstruction'],'formatting_verification':actual['formatting_verification'],'connection_verification':actual['connection_verification'],'list_exports':lists,'readback_file':str(out)}
