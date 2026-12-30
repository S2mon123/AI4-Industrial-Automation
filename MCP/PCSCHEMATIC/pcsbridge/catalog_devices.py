"""Stage explicit representations of one real V17 catalog device as one device."""
import hashlib,json,math
from pathlib import Path
from .errors import BridgeError

def representation_coverage(inventory,groups,selected):
    all_indices={item['index'] for item in inventory};chosen=set(selected)
    if len(chosen)!=len(selected) or not chosen<=all_indices:raise BridgeError('INVALID_ARGUMENT','Selected catalog representation indexes must be unique and present.')
    alternative_indices=set();missing=[];choices=[]
    for group in groups:
        sets=[set(v) for v in group['choices']];alternative_indices.update(set().union(*sets));active=[i for i,v in enumerate(sets) if chosen&v]
        if len(active)>1:raise BridgeError('CATALOG_ALTERNATIVES_CONFLICT','Conflicting bank/individual views of the same physical PLC channels cannot be placed together.')
        if not active:missing.append({'alternative_group':group['id'],'choices':group['choices']})
        elif not sets[active[0]]<=chosen:missing.append({'alternative_group':group['id'],'missing_indexes':sorted(sets[active[0]]-chosen)})
        else:choices.append({'alternative_group':group['id'],'choice':active[0],'indexes':sorted(sets[active[0]])})
    mandatory=all_indices-alternative_indices
    missing_mandatory=sorted(mandatory-chosen)
    return {'status':'PASS' if not missing and not missing_mandatory else 'PARTIAL','defined_representations':len(all_indices),'selected_representations':len(chosen),'missing_mandatory_indexes':missing_mandatory,'incomplete_alternative_groups':missing,'selected_alternative_groups':choices,'scope':'Catalog representation coverage only; electrical connectivity, mechanical macro and procurement quantity require independent native evidence.'}

def prepare(database,article,placements):
    if not isinstance(placements,list) or not 1<=len(placements)<=64:raise BridgeError('INVALID_ARGUMENT','Expected 1-64 explicit catalog representation placements.')
    indices=[]
    for p in placements:
        if not isinstance(p,dict) or set(p)!={'symbol_index','page','x_mm','y_mm'}:raise BridgeError('INVALID_ARGUMENT','Each placement requires symbol_index, page, x_mm and y_mm.')
        if type(p['symbol_index']) is not int or not 0<=p['symbol_index']<64 or type(p['page']) is not int or not 1<=p['page']<=100 or any(type(p[k]) not in (int,float) or not math.isfinite(p[k]) or abs(p[k])>10000 for k in ('x_mm','y_mm')):raise BridgeError('INVALID_ARGUMENT','Invalid bounded catalog placement.')
        indices.append(p['symbol_index'])
    # First exact selected record supplies actual alternatives and inventory.
    first=database.component(article,indices[0]);coverage=representation_coverage(first['binding']['symbol_inventory'],first['binding'].get('macro_alternative_groups',[]),indices)
    details=[]
    for index in indices:
        try:detail=first if index==indices[0] else database.component(article,index)
        except BridgeError as e:
            raise BridgeError(e.code,e.message,details={**(e.details or {}),'article':article,'selected_representation_index':index,'scope':'No replacement manufacturer pin order was inferred.'}) from e
        if detail['binding']['record_sha256']!=first['binding']['record_sha256'] or detail['binding']['database_sha256']!=first['binding']['database_sha256']:raise BridgeError('STALE_SOURCE','Catalog changed while selecting one device.')
        details.append(detail)
    return details,coverage

def stage(cfg,context,name,placements,details,coverage,database):
    if not isinstance(name,str) or not 1<=len(name)<=120:raise BridgeError('INVALID_ARGUMENT','Device tag must be explicit bounded text.')
    pages={};sources=[]
    for p,detail in zip(placements,details):
        index=p['symbol_index'];filename='symbol-'+str(index)+'.sym';target=context.target/filename;data=context.sources['symbol:'+str(index)].read_bytes()
        if hashlib.sha256(data).hexdigest()!=detail['symbol_sha256']:raise BridgeError('STALE_SOURCE','Selected native V17 symbol changed.')
        target.write_bytes(data);binding=detail['binding'];meta=detail['provenance'];record=detail['record']
        pins=[]
        if binding.get('pin_metadata'):
            pins=[{'id':'pin-'+str(i),'index':i,'expected_name':m['name']} for i,m in zip(binding['catalog_native_pin_order'],binding['pin_metadata'])]
        else:
            # Basic PINDATA ordering is checked by the existing catalog authoring
            # adapter; don't invent stable electrical endpoint indexes here.
            pins=[]
        symbol={'id':'representation-'+str(index),'device_id':'catalog-device','name':name,'file':str(target.relative_to(cfg.workspace)),'x_mm':p['x_mm'],'y_mm':p['y_mm'],'type':record[meta['type_field']],'article':record[meta['article_field']],'pin_names':detail['pin_names'],'component_binding':binding,'pins':pins}
        page=pages.setdefault(p['page'],{'id':'page-'+str(p['page']),'number':str(p['page']),'title':'V17 catalog device '+name+' / '+str(p['page']),'symbols':[]});page['symbols'].append(symbol);sources.append(detail)
    plan={'schema':'pcs-electrical-intent-1','title':'V17 real catalog device '+name,'devices':[{'id':'catalog-device','tag':name}],'pages':[pages[i] for i in sorted(pages)],'nets':[],'connections':[]}
    from .plans import validate
    checked=validate(plan,cfg,database);file=context.target/'device-plan.json';file.write_text(json.dumps(plan,ensure_ascii=False,indent=2),'utf8');(context.target/'catalog-device-provenance.json').write_text(json.dumps({'coverage':coverage,'representations':sources},ensure_ascii=False,indent=2),'utf8')
    return {'status':'PASS' if coverage['status']=='PASS' else 'PARTIAL','plan':str(file.relative_to(cfg.workspace)),'sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'validation':checked,'representation_coverage':coverage,'native_authored':False,'electrical_connectivity_verified':False}
