"""Strict contracts for native pneumatic diagrams and mechanical envelopes.

No inferred manufacturer data, procurement quantities or hydraulic simulation.
"""
import hashlib,json,math,re
from pathlib import Path
from .errors import BridgeError

def fail(message):raise BridgeError('INVALID_PLAN',message)
def exact(value,required,optional=()):
    if not isinstance(value,dict) or set(value)-set(required)-set(optional) or not set(required)<=set(value):fail('Unexpected or missing plan fields.')
def text(value):return isinstance(value,str) and 1<=len(value)<=160 and not any(ord(c)<32 for c in value)
def number(value):return type(value) in (int,float) and math.isfinite(value) and abs(value)<=10000
def pair(value):return isinstance(value,list) and len(value)==2 and all(number(x) for x in value)
def page_title(plan):
    title=plan.get('page_title',plan.get('title',''))
    if 'page_title' in plan and (not text(title) or len(title)>50):fail('Explicit native page title must be 1-50 characters.')
    if 'page_header' in plan and len(title)>50:fail('Selected native title block requires an explicit page_title of at most 50 characters; the full project title is retained separately.')
def digest(raw):return hashlib.sha256(raw).hexdigest()
def read_plan(cfg,filename,sha256):
    path=cfg.path(filename);raw=path.read_bytes()
    if len(raw)>2_000_000 or digest(raw)!=sha256:raise BridgeError('STALE_SOURCE','Plan digest differs or plan exceeds 2 MB.')
    try:value=json.loads(raw.decode('utf-8-sig'))
    except (ValueError,UnicodeError) as e:raise BridgeError('INVALID_PLAN','Plan must be UTF-8 JSON.') from e
    if not isinstance(value,dict):fail('Plan must be an object.')
    return path,value

def mechanical(plan,database=None,cfg=None):
    exact(plan,('schema','title','items'),('source','source_sha256','autoplace','page_header','page_title'))
    if plan['schema']!='pcs-mechanical-layout-1' or not text(plan['title']):fail('Expected pcs-mechanical-layout-1 and bounded title.')
    page_title(plan)
    if not isinstance(plan['items'],list) or not 1<=len(plan['items'])<=100:fail('Layout needs 1-100 objects.')
    from .source_pages import sources as source_inputs,header_source
    prepared=[];sources={**source_inputs(plan,cfg),**header_source(plan,cfg)};tags=set();auto=plan.get('autoplace')
    if auto is not None:
        exact(auto,('origin_mm','width_mm','item_gap_mm','row_gap_mm'))
        if not pair(auto['origin_mm']) or any(not number(auto[k]) or auto[k]<=0 for k in ('width_mm','item_gap_mm','row_gap_mm')):fail('Auto placement needs finite positive drawing-space widths/gaps, not inferred installation clearances.')
    for item in plan['items']:
        exact(item,('tag','kind'),('position_mm','article','dimensions_mm','provenance','scale','rotation','bind_existing'))
        if not text(item['tag']) or item['tag'] in tags or ('position_mm' in item and not pair(item['position_mm'])) or ('position_mm' not in item and auto is None):fail('Unique tags and finite/manual or automatic positions are required.')
        if type(item.get('bind_existing',False)) is not bool:fail('bind_existing must be boolean.')
        tags.add(item['tag']);scale=item.get('scale',1);rotation=item.get('rotation',0)
        if not number(scale) or not .01<=scale<=10 or type(rotation) is not int or rotation not in (0,900,1800,2700):fail('Scale/rotation outside supported range.')
        row=dict(item,scale=scale,rotation=rotation)
        if item['kind']=='catalog_envelope':
            if not text(item.get('article')) or any(k in item for k in ('dimensions_mm','provenance')):fail('Catalog envelopes derive dimensions and provenance from the database, not user overrides.')
            if database is None:fail('Catalog dimensions require the configured database.')
            _,meta=database.prepare();result=database.search(meta['article_field'],item['article'],limit=2)
            if len(result['rows'])!=1 or result['has_more']:fail('Mechanical article must identify one database record.')
            record=result['rows'][0];definition=record.get(meta['layout_symbol_field']) or ''
            match=re.fullmatch(r'#x(\d+(?:[.,]\d+)?)mmy(\d+(?:[.,]\d+)?)mm',definition,re.I)
            if not match:raise BridgeError('CAPABILITY_BLOCKED','This version supports exact rectangular MECTYPE dimensions; other mechanical macros are not substituted.',details={'definition':definition})
            dims=[float(x.replace(',','.')) for x in match.groups()]
            row.update(dimensions_mm=dims,type=record.get(meta['type_field']) or '',provenance={'kind':'native-catalog-MECTYPE','database_sha256':meta['source_sha256'],'record_sha256':digest(json.dumps(record,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf8')),'definition':definition})
            sources['database']=(Path(meta['snapshot']),meta['source_sha256'])
        elif item['kind'] in ('teaching_envelope','teaching_rail'):
            if 'article' in item or not text(item.get('provenance')):fail('Teaching geometry requires explicit provenance and cannot claim an article.')
        else:fail('Unsupported mechanical object kind.')
        dims=row.get('dimensions_mm')
        if not pair(dims) or any(x<=0 for x in dims):fail('Positive finite envelope dimensions are required.')
        prepared.append(row)
    if auto is not None:
        x,y=auto['origin_mm'];start=x;row_height=0
        for row in prepared:
            if 'position_mm' in row:continue
            w,h=[v*row['scale'] for v in row['dimensions_mm']]
            if row['rotation'] in (900,2700):w,h=h,w
            if w>auto['width_mm']:raise BridgeError('LAYOUT_CONFLICT','A native envelope is wider than the declared auto-placement row.')
            if x>start and x+w>start+auto['width_mm']:x=start;y+=row_height+auto['row_gap_mm'];row_height=0
            # Positions are library origins; quadrant rotation changes the bounding origin.
            shifts={0:(0,0),900:(w,0),1800:(w,h),2700:(0,h)};dx,dy=shifts[row['rotation']]
            row['position_mm']=[round(x+dx,3),round(y+dy,3)];x+=w+auto['item_gap_mm'];row_height=max(row_height,h)
    # Axis-aligned/quadrant envelopes: reject overlap rather than draw misleading mounting positions.
    boxes=[]
    for row in prepared:
        x,y=row['position_mm'];w,h=[v*row['scale'] for v in row['dimensions_mm']]
        corners=[(0,0),(w,0),(w,h),(0,h)];turn=row['rotation']//900
        corners=[[(a,b),(-b,a),(-a,-b),(b,-a)][turn] for a,b in corners]
        box=(x+min(a for a,b in corners),y+min(b for a,b in corners),x+max(a for a,b in corners),y+max(b for a,b in corners))
        # A rail intentionally underlies mounted envelopes; clearance/thermal design is not inferred.
        if row['kind']!='teaching_rail':
            for tag,other in boxes:
                if min(box[2],other[2])-max(box[0],other[0])>.001 and min(box[3],other[3])-max(box[1],other[1])>.001:raise BridgeError('LAYOUT_CONFLICT','Mechanical envelopes overlap.',details={'tags':[tag,row['tag']]})
            boxes.append((row['tag'],box))
    return {**plan,'items':prepared},sources

def pneumatic(plan,cfg):
    exact(plan,('schema','title','symbols','connections','isolated_pairs'),('source','source_sha256','page_header','page_title'))
    if plan['schema']!='pcs-pneumatic-diagram-1' or not text(plan['title']):fail('Expected pcs-pneumatic-diagram-1.')
    page_title(plan)
    if not isinstance(plan['symbols'],list) or not 2<=len(plan['symbols'])<=100:fail('Pneumatic diagram needs 2-100 explicitly selected symbols.')
    from .v17_assets import choose
    from .source_pages import sources as source_inputs,header_source
    symbols={};sources={**source_inputs(plan,cfg),**header_source(plan,cfg)}
    for item in plan['symbols']:
        exact(item,('id','name','relative','sha256','position_mm'),('rotation','assembly','scale','bind_existing','name_text_mm'))
        if not text(item['id']) or item['id'] in ('__plan__','__project__','__page_header__') or item['id'].startswith('assembly:') or item['id'] in symbols or not text(item['name']) or not pair(item['position_mm']):fail('Invalid pneumatic symbol identity or position.')
        if type(item.get('bind_existing',False)) is not bool:fail('bind_existing must be boolean.')
        if 'name_text_mm' in item and not pair(item['name_text_mm']):fail('Native name_text_mm must be finite XY coordinates in mm.')
        if item['name'] in {s['name'] for s in symbols.values()}:fail('Pneumatic symbol tags must be unique.')
        if type(item.get('rotation',0)) is not int or item.get('rotation',0) not in (0,900,1800,2700):fail('Only quadrant rotations are supported.')
        if not number(item.get('scale',1)) or not .01<=item.get('scale',1)<=10:fail('Native symbol scale must be finite, 0.01-10.')
        source,asset,installation=choose(cfg,'pneumatic_symbols',item['relative'],item['sha256'])
        symbols[item['id']]=dict(item,asset=asset);sources[item['id']]=(source,item['sha256'])
        if 'assembly' in item:
            from .pneumatic_assembly import PROFILE,HASHES
            assembly=item['assembly'];exact(assembly,('profile','spring','solenoid'),('coil_tag',))
            if 'coil_tag' in assembly and not text(assembly['coil_tag']):fail('Coil reference must be bounded text, not a manufacturer claim.')
            if assembly['profile']!=PROFILE or item['sha256']!=HASHES['body']:fail('Unknown/unreviewed V17 assembly profile or valve body.')
            for role in ('spring','solenoid'):
                operator=assembly[role];exact(operator,('relative','sha256'))
                if operator['sha256']!=HASHES[role]:fail('Unreviewed operator glyph.')
                op_source,op_asset,_=choose(cfg,'pneumatic_symbols',operator['relative'],operator['sha256'])
                sources['assembly:'+item['id']+':'+role]=(op_source,operator['sha256'])
    from .pneumatic_assembly import HASHES
    body_uses=[s for s in symbols.values() if s['sha256']==HASHES['body']]
    if any('assembly' in s for s in body_uses) and any('assembly' not in s for s in body_uses):fail('Do not mix a stock pressure-pilot body and its in-document monostable composition in one diagram.')
    ids=set();pairs=set()
    for kind in ('connections','isolated_pairs'):
        rows=plan[kind]
        if not isinstance(rows,list) or not 1<=len(rows)<=500:fail('Declare 1-500 routes and 1-500 explicit isolation controls.')
        for row in rows:
            exact(row,('id','from','to'),('via_mm',) if kind=='connections' else ())
            if not text(row['id']) or row['id'] in ids:fail('Route/control IDs must be unique.')
            ids.add(row['id']);keys=[]
            for side in ('from','to'):
                e=row[side];exact(e,('symbol_id','pin','expected_name'))
                if e['symbol_id'] not in symbols or type(e['pin']) is not int or not 0<=e['pin']<2048 or not isinstance(e['expected_name'],str) or len(e['expected_name'])>160:fail('Each port needs a verified symbol, index and exact native name.')
                keys.append((e['symbol_id'],e['pin']))
            key=tuple(sorted(keys))
            if keys[0]==keys[1] or key in pairs:fail('Self/duplicate/conflicting route declaration.')
            pairs.add(key)
            via=row.get('via_mm',[])
            if not isinstance(via,list) or len(via)>30 or not all(pair(x) for x in via):fail('Route bends must be finite XY positions.')
    return dict(plan,symbols=list(symbols.values())),sources
