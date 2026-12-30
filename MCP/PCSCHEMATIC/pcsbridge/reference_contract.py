"""Hash-bound native reconstruction contract for a user-provided reference audit.

It does not import EPLAN binaries, execute source content, or claim the reference
contains verified manufacturer macros or procurement data.
"""
import hashlib,json,math
from .errors import BridgeError

def validate(spec,cfg):
    allowed={'schema','audit','graphics','design','vectors','assets','font','pages','revision','catalog'}
    if not isinstance(spec,dict) or set(spec)-allowed or spec.get('schema')!='native-reference-rebuild-1':raise BridgeError('INVALID_PLAN','Expected a bounded native-reference-rebuild-1 specification.')
    hashes={}
    for key in ('audit','graphics','design','vectors',*(['catalog'] if spec.get('catalog') else [])):
        record=spec[key]
        if set(record)!= {'file','sha256'}:raise BridgeError('INVALID_PLAN','Reference inputs need an exact filename and digest.')
        p=cfg.path(record['file']);raw=p.read_bytes()
        if len(raw)>12_000_000 or hashlib.sha256(raw).hexdigest()!=record['sha256']:raise BridgeError('STALE_SOURCE','Reference source digest changed.')
        hashes[record['file']]=record['sha256']
    if spec['font'] not in ('SimSun','Microsoft YaHei','Arial'):raise BridgeError('INVALID_PLAN','Unsupported explicit reference font.')
    pages=spec['pages']
    if not isinstance(pages,list) or not pages or len(pages)>100 or len(set(pages))!=len(pages) or any(type(n) is not int or not 1<=n<=100 for n in pages):raise BridgeError('INVALID_PLAN','Pages must be unique positive source page numbers.')
    audit=json.loads(cfg.path(spec['audit']['file']).read_text('utf8'))
    def bounded(value,depth=0):
        if depth>24:raise BridgeError('RESOURCE_LIMIT','Reference nesting is excessive.')
        if isinstance(value,float) and (not math.isfinite(value) or abs(value)>1e15):raise BridgeError('INVALID_PLAN','Non-finite or excessive reference number.')
        if isinstance(value,str) and len(value)>16000:raise BridgeError('RESOURCE_LIMIT','Reference string limit.')
        if isinstance(value,(list,dict)):
            if len(value)>20000:raise BridgeError('RESOURCE_LIMIT','Reference collection limit.')
            for item in (value.values() if isinstance(value,dict) else value):bounded(item,depth+1)
    for key in ('audit','graphics','design','vectors'):bounded(json.loads(cfg.path(spec[key]['file']).read_text('utf8')))
    if audit.get('schema')!='reference-native-audit-2' or len(audit['pages'])>100:raise BridgeError('INVALID_PLAN','Unsupported bounded source audit schema.')
    if not set(pages)<=set(int(p['page'].lstrip('/')) for p in audit['pages']):raise BridgeError('INVALID_PLAN','Requested source page does not exist.')
    functions={}
    for p in audit['pages']:
        if len(p['function_details'])>1000:raise BridgeError('RESOURCE_LIMIT','Reference page function limit.')
        for f in p['function_details']:
            if f['object_id'] in functions or f['symbol'] not in spec['assets'] and f['symbol'] not in ('DC','PLCC','TDEF'):raise BridgeError('INVALID_PLAN','Duplicate reference identity or unsupported native stock role.')
            functions[f['object_id']]=f
    if len(audit['placed_edges'])>5000:raise BridgeError('RESOURCE_LIMIT','Reference edge count limit.')
    for e in audit['placed_edges']:
        for side in ('start','end'):
            f=functions.get(e[side+'_object_id'])
            if f is None or e[side+'_index'] not in {p['index'] for p in f['pin_geometry']}:raise BridgeError('INVALID_PLAN','Source edge has an unresolved native port.')
    if not isinstance(spec['assets'],dict) or len(spec['assets'])>50:raise BridgeError('INVALID_PLAN','Bounded explicit stock symbols required.')
    stock=cfg.executable.parent/'SYMBOL'
    for kind,record in spec['assets'].items():
        if set(record)!={'file','vendor_relative','sha256'}:raise BridgeError('INVALID_PLAN','Stock symbol binding differs from contract.')
        p=cfg.path(record['file']);source=(stock/record['vendor_relative']).resolve()
        if stock.resolve() not in source.parents or source.suffix.casefold()!='.sym':raise BridgeError('PATH_REFUSED','Stock symbol must stay in selected vendor library.')
        digest=hashlib.sha256(p.read_bytes()).hexdigest()
        if digest!=record['sha256'] or hashlib.sha256(source.read_bytes()).hexdigest()!=digest:raise BridgeError('STALE_SOURCE','Stock symbol source differs from its selected native installation.')
        hashes[record['file']]=digest
    catalog_sources={}
    if spec.get('catalog'):
        from .database import ComponentDatabase
        db=ComponentDatabase(cfg);records=json.loads(cfg.path(spec['catalog']['file']).read_text('utf8'))
        for record in records:
            response=record.get('response',{});rows=response.get('rows',[])
            if not rows:continue
            actual=db.search('TYPE',record['model'],match='exact',limit=5,columns=['EANNUMBER','TYPE','PCSTYPE','MECTYPE','UKDESCRIPT','PINDATA'])
            if rows!=actual['rows']:raise BridgeError('CATALOG_BINDING_MISMATCH','Source-selected catalog match differs from the actual current read-only database snapshot.')
            prov=actual['provenance'];catalog_sources['database']={'path':prov['snapshot'],'sha256':prov['source_sha256']}
    return {'valid':True,'source_hashes':hashes,'catalog_sources':catalog_sources,'pages':pages,'tier':'offline-reference-contract','native_verified':False}
