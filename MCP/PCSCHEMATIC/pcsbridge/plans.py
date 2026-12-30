import math
from .errors import BridgeError

def validate(plan,cfg,database=None):
    def fail(message):raise BridgeError('INVALID_PLAN',message)
    allowed={'title','pages','page_data_definitions'}
    semantic=isinstance(plan,dict) and plan.get('schema')=='pcs-electrical-intent-1'
    if semantic:allowed|={'schema','devices','nets','connections','junctions','crossovers','references','verification_mode'}
    if not isinstance(plan,dict) or set(plan)-allowed:fail('Unknown plan fields or schema.')
    definitions=plan.get('page_data_definitions',[])
    if not isinstance(definitions,list) or len(definitions)>100 or any(not isinstance(x,str) or not x.strip() or len(x)>160 for x in definitions) or len(set(definitions))!=len(definitions):fail('Page data definitions must be unique explicit field names.')
    if 'verification_mode' in plan and plan['verification_mode'] not in ('exact-native-edges-1','native-net-paths-1'):fail('Unknown explicit native verification mode.')
    if not isinstance(plan.get('title'),str) or not 1<=len(plan['title'])<=200:fail('Title must be 1-200 characters.')
    if not isinstance(plan.get('pages'),list) or not 1<=len(plan['pages'])<=100:fail('Expected 1-100 pages.')
    files={};catalog_sources={};component_coverage=[]
    def number(v):return type(v) in (int,float) and math.isfinite(v) and abs(v)<=10000
    numbers=set();all_ids=set();names=set()
    for p in plan['pages']:
        if not isinstance(p,dict) or set(p)-{'title','number','symbols','lines','texts','id','page_function','ref_des_location','ref_des_function','graphics_verification','page_header','page_data','drawing_area_mm'}:fail('Unknown page field.')
        if 'page_data' in p and (not isinstance(p['page_data'],dict) or any(k not in definitions or not isinstance(v,str) or len(v)>500 for k,v in p['page_data'].items())):fail('Page data must refer to explicitly declared definitions and bounded text values.')
        if 'page_header' in p:
            header=cfg.path(p['page_header'])
            if header.suffix.lower()!='.sym' or header.stat().st_size>4_000_000:fail('An explicit bounded native page-header SYM is required.')
            import hashlib
            files[p['page_header']]=hashlib.sha256(header.read_bytes()).hexdigest()
        if 'graphics_verification' in p and p['graphics_verification']!='native-stroke-union-1':fail('Unknown graphics verification mode.')
        if not all(isinstance(p.get(k),str) and 1<=len(p[k])<=200 for k in ('title','number')):fail('Page title and number are required.')
        if p['number'] in numbers:fail('Duplicate page number.')
        numbers.add(p['number'])
        if not semantic and any(k in p for k in ('id','page_function','ref_des_location','ref_des_function')):
            fail('Extended page fields require the versioned intent schema.')
        if 'page_function' in p and (type(p['page_function']) is not int or not 0<=p['page_function']<=15):fail('PageFunction must be a V17 integer enum value 0-15.')
        for field in ('ref_des_location','ref_des_function'):
            if field in p and (not isinstance(p[field],str) or len(p[field])>160):fail('Reference designation must be explicit text up to 160 characters.')
        texts=p.get('texts',[])
        if not isinstance(texts,list) or len(texts)>1000:fail('At most 1000 native texts per page.')
        text_ids=set()
        for text in texts:
            if not isinstance(text,dict) or set(text)-{'id','value','x_mm','y_mm','height_mm','font','bold','max_chars','rotation'}:fail('Unknown native text field.')
            if not isinstance(text.get('id'),str) or text['id'] in text_ids:fail('Text ID must be unique on its page.')
            text_ids.add(text['id'])
            if not isinstance(text.get('value'),str) or not 1<=len(text['value'])<=4000:fail('Text must be 1-4000 characters.')
            if not all(number(text.get(k)) for k in ('x_mm','y_mm')):fail('Native text position must be finite mm.')
            if type(text.get('height_mm',3)) not in (int,float) or not 1<=text.get('height_mm',3)<=20:fail('Text height must be 1-20 mm.')
            if 'font' in text and text['font'] not in ('Arial','Tahoma','Lucida Sans Unicode','PCSCHEMATIC'):fail('Choose a verified V17 font family.')
            if 'bold' in text and type(text['bold']) is not bool:fail('bold must be boolean.')
            if 'max_chars' in text and (type(text['max_chars']) is not int or not 1<=text['max_chars']<=250):fail('Native FieldWidth is a character count, 1-250, not a millimeter width.')
            if type(text.get('rotation',0)) is not int or not 0<=text.get('rotation',0)<3600:fail('Text rotation must be integer tenths of a degree.')
        if not isinstance(p.get('symbols',[]),list) or len(p.get('symbols',[]))>1000:fail('Symbol count limit.')
        ids=set()
        for s in p.get('symbols',[]):
            if not isinstance(s,dict) or set(s)-{'id','file','name','x_mm','y_mm','rotation','type','article','pin_names','component_binding','device_id','pins','variant','name_text'}:fail('Unknown symbol field.')
            if 'name_text' in s:
                from .text_layout import validate as validate_name_text
                validate_name_text(s['name_text'])
            if not all(isinstance(s.get(k),str) and 1<=len(s[k])<=160 for k in ('id','file','name')):fail('Symbol id, file and name required.')
            if s['id'] in ids:fail('Duplicate symbol id.')
            ids.add(s['id'])
            if s['id'] in all_ids:fail('Symbol IDs must be unique across the complete project.')
            all_ids.add(s['id'])
            if not semantic:
                if s['name'] in names:fail('Repeated device names require a versioned device/representation model.')
                names.add(s['name'])
                if any(k in s for k in ('device_id','pins','variant')):fail('Symbol semantics require the versioned intent schema.')
            if not all(number(s.get(k)) for k in ('x_mm','y_mm')):fail('Finite coordinates in mm required.')
            if type(s.get('rotation',0)) is not int or not 0<=s.get('rotation',0)<3600:fail('Rotation must be integer tenths of a degree, 0-3599.')
            for key in ('type','article'):
                if key in s and (not isinstance(s[key],str) or len(s[key])>200):fail('Component type/article must be explicit text up to 200 characters.')
            if 'pin_names' in s and (not isinstance(s['pin_names'],list) or len(s['pin_names'])>2048 or any(not isinstance(x,str) or len(x)>80 for x in s['pin_names'])):fail('pin_names must be explicit strings up to 80 characters each.')
            f=cfg.path(s['file'])
            if f.suffix.lower()!='.sym' or f.stat().st_size>4_000_000:fail('Workspace SYM file up to 4 MB required.')
            import hashlib
            files[s['file']]=hashlib.sha256(f.read_bytes()).hexdigest()
            if any(s.get(k) for k in ('type','article','pin_names')) and 'component_binding' not in s:
                raise BridgeError('CATALOG_BINDING_REQUIRED','Type, article and manufacturer pin data require a verifiable catalog binding.',details={'symbol':s['id']})
            if 'component_binding' in s:
                binding=s['component_binding']
                if not isinstance(binding,dict) or not isinstance(binding.get('article'),str) or type(binding.get('symbol_index')) is not int:fail('Invalid catalog binding.')
                if database is None:
                    from .database import ComponentDatabase
                    database=ComponentDatabase(cfg)
                actual=database.component(binding['article'],binding['symbol_index'],binding['library_selection']) if 'library_selection' in binding else database.component(binding['article'],binding['symbol_index'])
                if binding!=actual['binding']:raise BridgeError('CATALOG_BINDING_MISMATCH','Catalog version, record or associated symbol inventory differs from reviewed binding.')
                meta=actual['provenance'];row=actual['record']
                if s.get('type')!=row[meta['type_field']] or s.get('article')!=row[meta['article_field']] or s.get('pin_names')!=actual['pin_names'] or files[s['file']]!=actual['symbol_sha256']:
                    raise BridgeError('CATALOG_BINDING_MISMATCH','Symbol bytes, type, article or pins differ from the bound catalog record.')
                catalog_sources['database']={'path':meta['snapshot'],'sha256':meta['source_sha256']}
                for i,source in enumerate(binding.get('macro_sources',[])):catalog_sources['macro:'+source['sha256']]={'path':source['path'],'sha256':source['sha256']}
                for item in binding['symbol_inventory']:
                    if item['mapping']=='RESOLVED':catalog_sources['symbol:'+str(item['index'])+':'+item['sha256']]={'path':item['file'],'sha256':item['sha256']}
                    if item.get('original_file'):catalog_sources['original-symbol:'+str(item['index'])+':'+item['original_sha256']]={'path':item['original_file'],'sha256':item['original_sha256']}
                component_coverage.append({'symbol_id':s['id'],'defined_representations':actual['symbol_count'],'placed_representation':actual['symbol_index'],
                                           'status':'PARTIAL' if actual['symbol_count']>1 else 'PASS','scope':'selected catalog representation only'})
        lines=p.get('lines',[])
        if not isinstance(lines,list) or len(lines)>2000:fail('Line count limit.')
        for line in lines:
            if not isinstance(line,dict) or set(line)-{'points_mm','electrical'}:fail('Unknown line field.')
            pts=line.get('points_mm')
            if not isinstance(pts,list) or not 2<=len(pts)<=1000:fail('Line requires 2-1000 points.')
            if any(not isinstance(v,list) or len(v)!=2 or not all(number(x) for x in v) for v in pts):fail('Points must be finite [x,y] mm coordinates.')
            if type(line.get('electrical',False)) is not bool:fail('electrical must be boolean.')
            if p.get('graphics_verification') and line.get('electrical',False):fail('Stroke-union verification is restricted to non-electrical graphics.')
    if semantic:
        from .intent import validate_intent
        semantics=validate_intent(plan)
        if not semantics['valid']:raise BridgeError('INVALID_INTENT','Electrical intent is inconsistent.',details=semantics)
        for connection in plan.get('connections',[]):
            reference=connection.get('via_reference')
            if reference:
                f=cfg.path(reference['file'])
                if f.suffix.lower()!='.sym' or f.stat().st_size>4_000_000:fail('Native signal requires a bounded workspace SYM file.')
                import hashlib
                files[reference['file']]=hashlib.sha256(f.read_bytes()).hexdigest()
                vendor=cfg.executable.parent/'SYMBOL/MISC/SGSIGNAL.SYM' if cfg.executable else None
                if vendor is None or not vendor.is_file() or hashlib.sha256(vendor.read_bytes()).hexdigest()!=files[reference['file']]:
                    raise BridgeError('CAPABILITY_BLOCKED','Cross-page routes require an exact copy of the selected V17 MISC/SGSIGNAL.SYM.')
                catalog_sources['signal:'+files[reference['file']]]={'path':str(vendor),'sha256':files[reference['file']]}
        for p in plan['pages']:
            for symbol in p.get('symbols',[]):
                if symbol.get('variant',0)!=0:semantics['blocked_capabilities'].append({'capability':'native-symbol-variant','status':'BLOCKED','symbol':symbol['id']})
            if p.get('page_function',0) not in (0,1):
                semantics['blocked_capabilities'].append({'capability':'native-page-function-value','status':'BLOCKED','page':p['id'],'value':p['page_function']})
            if any(l.get('electrical',False) for l in p.get('lines',[])):fail('Semantic plans route electrical connections through from/to pin IDs, never raw lines.')
        if plan.get('references'):semantics['blocked_capabilities'].append({'capability':'native-cross-page-reference','status':'BLOCKED'})
        if semantics['blocked_capabilities']:semantics['status']='BLOCKED'
    else:semantics={'status':'NOT_CHECKED','native_connectivity_verified':False,'reason':'Legacy graphics plan has no electrical intent schema.'}
    if semantic:
        counts={}
        for p in plan['pages']:
            for s in p.get('symbols',[]):counts[s['device_id']]=counts.get(s['device_id'],0)+1
        for device,count in counts.items():
            if count<=1:continue
            representations=[s for p in plan['pages'] for s in p.get('symbols',[]) if s['device_id']==device]
            bindings=[s.get('component_binding') for s in representations]
            if not all(bindings) or len({(b['article'],b['database_sha256'],b['record_sha256']) for b in bindings})!=1:
                raise BridgeError('CATALOG_BINDING_REQUIRED','Multi-symbol native grouping requires all representations bound to the same real catalog device.')
            selected={b['symbol_index'] for b in bindings}
            alternatives=bindings[0].get('macro_alternative_groups',[])
            for group in alternatives:
                active=[set(choice)&selected for choice in group['choices']]
                if sum(bool(x) for x in active)>1:
                    raise BridgeError('CATALOG_ALTERNATIVES_CONFLICT','A physical PLC I/O group cannot simultaneously use alternative bank and individual representations.',details={'device':device,'alternative_group':group['id']})
            complete=selected==set(range(len(bindings[0]['symbol_inventory']))) and len(selected)==count
            for coverage in component_coverage:
                if coverage['symbol_id'] in {s['id'] for s in representations}:
                    coverage['status']='PASS' if complete else 'PARTIAL';coverage['scope']='all catalog representations grouped' if complete else 'incomplete native device representation set'
    else:
        for p in plan['pages']:
            if any(l.get('electrical',False) for l in p.get('lines',[])):
                semantics.update(status='PARTIAL',reason='Electrical lines without declared pin-pair intent cannot prove electrical completion.')
    from .plan_layout import check as check_layout
    layout=check_layout(plan,cfg)
    return {'valid':True,'source_hashes':files,'catalog_sources':catalog_sources,'component_coverage':component_coverage,'pages':len(plan['pages']),'semantics':semantics,'layout_preflight':layout,
            'tier':'offline-plan-validation','native_verified':False,
            'limits':['No device article is invented or selected by this plan.','Electrical line geometry alone does not prove a native join.']}
