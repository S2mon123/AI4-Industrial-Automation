"""Exact, display-only native page-text moves with stored/native preservation checks."""
import collections,hashlib,json,math,shutil
from .errors import BridgeError
from .offline import decode,TOKEN

def validate(edits):
    if not isinstance(edits,list) or not 1<=len(edits)<=200:raise BridgeError('INVALID_PLAN','Expected 1-200 page-text moves.')
    seen=set()
    for e in edits:
        if not isinstance(e,dict) or set(e)!={'page','value','source_position_mm','x_mm','y_mm'}:raise BridgeError('INVALID_PLAN','Page-text moves require page, exact value, source_position_mm, x_mm and y_mm only.')
        if type(e['page']) is not int or not 1<=e['page']<=250 or not isinstance(e['value'],str) or not 1<=len(e['value'])<=4000:raise BridgeError('INVALID_PLAN','Invalid page-text selector.')
        p=e['source_position_mm']
        if not isinstance(p,list) or len(p)!=2:raise BridgeError('INVALID_PLAN','source_position_mm must be exact world XY millimeters.')
        if any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>10000 for v in [*p,e['x_mm'],e['y_mm']]):raise BridgeError('INVALID_PLAN','Page-text coordinates must be finite and within10000mm.')
        key=(e['page'],e['value'],tuple(round(v*1000) for v in p))
        if key in seen:raise BridgeError('INVALID_PLAN','Duplicate exact page-text selector.')
        seen.add(key)
    return edits

def text_records(raw):
    page=None;number=0;rows=[]
    for line in decode(raw).splitlines():
        if not line.startswith('.'):continue
        f=[m.group()[1:-1] if m.group()[:1] in ('"',"'") else m.group() for m in TOKEN.finditer(line)]
        if not f:continue
        if f[0]=='.PCsCADSymbol':page=None
        elif f[0]=='.PageNo':number+=1;page=number
        elif f[0]=='.Text' and page is not None:rows.append((page,f))
    return rows

def verify_stored_texts(before_raw,after_raw,edits):
    rows=text_records(before_raw)
    for e in edits:
        xy=[round(v*1000) for v in e['source_position_mm']]
        found=[f for page,f in rows if page==e['page'] and f[1]==e['value'] and [float(f[2]),float(f[3])]==xy]
        if len(found)!=1:raise BridgeError('AMBIGUOUS_TEXT','Stored source text does not have one exact value/position match.',details={'page':e['page'],'matches':len(found)})
        found[0][2]=str(round(e['x_mm']*1000));found[0][3]=str(round(e['y_mm']*1000))
    counter=lambda values:collections.Counter(json.dumps([p,f],ensure_ascii=False) for p,f in values)
    if counter(rows)!=counter(text_records(after_raw)):raise BridgeError('UNINTENDED_DISPLAY_CHANGE','Page text value, font, style, rotation or an unselected text changed.')
    return True

def move_copy(adapter,source,edits,target):
    from .native import items,text_layout_row
    from .measurements import stored_design_records,symbol_signature,line_signature
    from .topology import relation_signature
    validate(edits);adapter.connect();adapter.cfg.writable()
    if target.exists():raise BridgeError('EXISTS','New page-text output already exists.')
    source_raw=source.read_bytes();source_hash=hashlib.sha256(source_raw).hexdigest()
    target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target);target.chmod(0o600)
    before=adapter.capture(target);before_geometry=stored_design_records(source_raw)[0]
    doc=adapter._open(target);checks=[]
    try:
        for e in edits:
            if e['page']>doc.Drawing.Pages.Count:raise BridgeError('INVALID_PLAN','Page-text move exceeds document pages.')
            texts=items(doc.Drawing.Pages.Item(e['page']-1).Texts,2000);xy=[round(v*1000)/1000 for v in e['source_position_mm']]
            found=[t for t in texts if str(t.Value)==e['value'] and text_layout_row(t)['position_mm'][:2]==xy]
            if len(found)!=1:raise BridgeError('AMBIGUOUS_TEXT','Native source text needs one exact value/position match.',details={'page':e['page'],'matches':len(found)})
            t=found[0];old=text_layout_row(t);t.SetPosition(round(e['x_mm']*1000),round(e['y_mm']*1000),0);checks.append({'edit':e,'before':old})
        doc.Saved=False;doc.SaveAs(str(target))
    finally:doc.Close(False,'')
    after_raw=target.read_bytes()
    if stored_design_records(after_raw)[0]!=before_geometry:raise BridgeError('UNINTENDED_GEOMETRY_CHANGE','Page-text move changed stored symbol, pin, line, library or reference geometry/style.')
    verify_stored_texts(source_raw,after_raw,edits);after=adapter.capture(target)
    if symbol_signature(before)!=symbol_signature(after) or line_signature(before)!=line_signature(after):raise BridgeError('UNINTENDED_GEOMETRY_CHANGE','Actual native symbols, pins, labels or strokes changed during page-text movement.')
    for c in checks:
        e=c['edit'];matches=[t for t in after['pages'][e['page']-1]['texts'] if t['value']==e['value'] and t['position_mm']==[round(e['x_mm']*1000)/1000,round(e['y_mm']*1000)/1000,0]]
        if len(matches)!=1 or any(matches[0][k]!=c['before'][k] for k in ('value','rotation','height_mm','font')):raise BridgeError('READBACK_MISMATCH','Requested page-text position/style did not survive native reopen.')
        c['after']=matches[0]
    old_edges,old_issues=relation_signature(before);new_edges,new_issues=relation_signature(after)
    if old_edges!=new_edges:raise BridgeError('READBACK_MISMATCH','Observed native relationship signature changed during page-text movement.')
    if source.read_bytes()!=source_raw:raise BridgeError('SOURCE_CHANGED_DURING_JOB','Original source changed during page-text movement.')
    (target.parent/'page-text-verification.json').write_text(json.dumps({'edits':checks,'source_sha256':source_hash,'source_unchanged':True,'stored_geometry_preserved':True,'stored_text_style_and_unselected_texts_preserved':True,'observed_relations_preserved':not(old_issues or new_issues)},ensure_ascii=False,indent=2),'utf8')
    return {'status':'PARTIAL','file':str(target),'sha256':hashlib.sha256(after_raw).hexdigest(),'source_sha256':source_hash,'reopened':True,'readback':after,'formatting_verification':{'status':'PASS','checks':checks,'source_unchanged':True,'native_symbols_pins_strokes_and_stored_styles_preserved':True},'observed_relations_preserved':not(old_issues or new_issues),'relationship_coverage_issues':old_issues+new_issues,'electrical_connectivity_verified':False,'scope':'Exact page-text display moves; equality of observed relationships is not a complete native net review.'}
