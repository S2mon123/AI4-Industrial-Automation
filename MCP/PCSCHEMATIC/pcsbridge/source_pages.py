"""Append native authoring pages to a frozen source; preserve earlier pages."""
import hashlib
from pathlib import Path
from .errors import BridgeError
from .native import items

def sources(plan,cfg):
    if ('source' in plan)!=('source_sha256' in plan):raise BridgeError('INVALID_PLAN','Source page authoring requires both source and source_sha256.')
    if 'source' not in plan:return {}
    if cfg is None:raise BridgeError('INVALID_PLAN','Source page authoring needs an isolated configuration.')
    file=cfg.path(plan['source'])
    if file.suffix.lower()!='.pro' or file.stat().st_size>24_000_000 or hashlib.sha256(file.read_bytes()).hexdigest()!=plan['source_sha256']:raise BridgeError('STALE_SOURCE','Source project must match its exact reviewed digest.')
    return {'__project__':(file,plan['source_sha256'])}

def header_source(plan,cfg):
    if 'page_header' not in plan:return {}
    from .capability_plans import exact
    from .v17_assets import choose
    spec=plan['page_header'];exact(spec,('kind','relative','sha256'))
    if spec['kind'] not in ('page_headers','chinese_headers'):raise BridgeError('INVALID_PLAN','Page header must come from a selected V17 header category.')
    path,_,_=choose(cfg,spec['kind'],spec['relative'],spec['sha256'])
    return {'__page_header__':(path,spec['sha256'])}

def load_header(doc,page,files):
    if '__page_header__' in files:
        from .header_fields import ensure
        ensure(doc.Drawing,Path(files['__page_header__']))
        if not page.LoadPageHeader(str(files['__page_header__'])):raise BridgeError('NATIVE_HEADER_FAILED','V17 did not load the selected native page header.')

def page_signature(snapshot):
    result=[]
    for page in snapshot['pages']:
        symbols=[]
        for s in page['symbols']:
            symbols.append({k:s[k] for k in ('name','type','article','position_mm','rotation','scale_factor','symbol_type','component_group','component_position','state','with_reference','name_text_layout')})
            symbols[-1]['pins']=[{k:c[k] for k in ('index','name','function','electrical','position_mm')} for c in s['pins']]
        result.append({'number':page['number'],'title':page['title'],'function':page['page_function'],'page_data':page['page_data'],'symbols':symbols,
                       'lines':[{k:l[k] for k in ('electrical','signals_joined','points_mm')} for l in page['lines']],
                       'texts':[{k:t[k] for k in ('value','font','height_mm','position_mm','rotation')} for t in page['texts']]})
    return result

def open_page(adapter,plan,files,target):
    import json,time
    def progress(stage,**fields):
        with (target.parent/'source-page-progress.jsonl').open('a',encoding='utf8') as stream:stream.write(json.dumps({'stage':stage,'monotonic':time.monotonic(),**fields})+'\n')
    progress('open-page-start',has_source='__project__' in files)
    if '__project__' not in files:
        doc=adapter._new('',target);doc.Drawing.Title=plan['title'];page=doc.Drawing.Pages.Item(0);page.PageNumber='1';page.Title=plan.get('page_title',plan['title'])
        try:load_header(doc,page,files)
        except Exception:doc.Close(False,'');raise
        return doc,page,None,1,{},1
    source=Path(files['__project__']);progress('source-open-start');doc=adapter._open(source);progress('source-opened')
    try:
        before=adapter._inventory(doc,source,True);count=len(before['pages']);progress('source-inventory',pages=count)
        if count>=250:raise BridgeError('RESOURCE_LIMIT','Source already has the native page limit.')
        devices={};maximum=0
        for p in before['pages']:
            for s in p['symbols']:
                devices.setdefault(s['name'],[]).append(s);maximum=max(maximum,s['component_group'])
        numbers={p['number'] for p in before['pages']};number=count+1
        while str(number) in numbers:number+=1
        progress('page-add-start');page=doc.Drawing.Pages.Add(0,'');progress('page-added');page.PageNumber=str(number);page.Title=plan.get('page_title',plan['title'])
        progress('header-load-start');load_header(doc,page,files);progress('header-loaded')
        return doc,page,before,count+1,devices,maximum+1
    except Exception:
        doc.Close(False,'');raise

def group_for(tag,article,type_name,devices,next_group,explicit=False):
    rows=devices.get(tag,[])
    if not rows:
        if explicit:raise BridgeError('DEVICE_BINDING_REQUIRED','Explicit existing-device binding refers to a missing native source device.',details={'tag':tag})
        return next_group,next_group+1
    if not explicit:raise BridgeError('DEVICE_BINDING_REQUIRED','Tag exists in the source; explicit existing-device binding is required.',details={'tag':tag})
    groups={s['component_group'] for s in rows};articles={s['article'] for s in rows if s['article']};types={s['type'] for s in rows if s['type']}
    if len(groups)!=1 or min(groups)<=0 or articles!=({article} if article else set()) or types!=({type_name} if type_name else set()):raise BridgeError('CATALOG_BINDING_MISMATCH','Existing native device group/type/article does not match this representation.',details={'tag':tag,'groups':sorted(groups),'articles':sorted(articles),'types':sorted(types)})
    return next(iter(groups)),next_group

def preserved(before,after):
    if before is None:return {'source_mode':'new-project','original_pages_preserved':True}
    count=len(before['pages']);subset=dict(after,pages=after['pages'][:count])
    import copy
    subset=copy.deepcopy(subset)
    for old,new in zip(before['pages'],subset['pages']):
        extra=set(new['page_data'])-set(old['page_data'])
        if any(new['page_data'][key]!='' for key in extra):return {'source_mode':'append-to-frozen-copy','original_pages':count,'original_pages_preserved':False,'reason':'New global page data field has a nonempty value on an original page.'}
        for key in extra:new['page_data'].pop(key)
    equal=page_signature(before)==page_signature(subset)
    return {'source_mode':'append-to-frozen-copy','original_pages':count,'original_pages_preserved':equal,'scope':'Original native electrical identities, pins, geometry, labels and user texts. Derived reference display may recalculate; complete native path review is separate.'}
