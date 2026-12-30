"""Readback-derived inventory with explicit design-count/procurement separation."""
import csv,json,re
from collections import defaultdict
from .exports import safe,write_lists

def summarize(snapshot):
    groups=defaultdict(list);issues=[];io=[]
    for page in snapshot['pages']:
        for symbol in page['symbols']:
            if symbol['symbol_type']==10 or symbol.get('engiaxis_role')=='layout-aid':continue # virtual signals/layout aids are not hardware
            group=symbol['component_group']
            if group<=0:
                issues.append({'name':symbol['name'],'code':'UNASSIGNED_NATIVE_DEVICE_GROUP'})
                key=('unassigned',page['number'],symbol['handle'])
            else:key=('native_group',group)
            groups[key].append((page,symbol))
            for pin in symbol['pins']:
                # Exact V17 PLC names/functions; no invented address map.
                if symbol['symbol_type']!=12:continue # V17 st_Plc=12; st_Data=13 is not PLC
                for candidate in (pin['name'],pin.get('function') or ''):
                    address=candidate.strip()
                    if re.fullmatch(r'[%]?[IQ](?:[BWD])?\d+(?:\.\d+)?',address,re.I):
                        io.append({'native_group':group if group>0 else None,'native_handle':symbol['handle'],'device':symbol['name'],'address':address,'pin_name':pin['name'],'pin_function':pin.get('function'),'page':page['number'],'pin_index':pin['index']});break
    devices=[]
    for key,rows in groups.items():
        names={s['name'] for p,s in rows};articles={s['article'] for p,s in rows if s['article']};types={s['type'] for p,s in rows if s['type']}
        if len(names)!=1 or len(articles)>1 or len(types)>1:issues.append({'native_group':str(key),'code':'CONFLICTING_NATIVE_DEVICE_METADATA'})
        devices.append({'native_group':key[1] if key[0]=='native_group' else None,'names':sorted(names),'article':next(iter(articles)) if len(articles)==1 else None,'type':next(iter(types)) if len(types)==1 else None,'representation_count':len(rows),'pages':sorted({p['number'] for p,s in rows}),'design_instance_count':1 if key[0]=='native_group' and len(names)==1 and len(articles)<=1 and len(types)<=1 else None,'procurement_quantity':None})
    by_article=defaultdict(list)
    name_owners=defaultdict(list)
    for device in devices:
        for name in device['names']:name_owners[name].append(device)
    for name,owners in name_owners.items():
        if len(owners)>1:
            issues.append({'name':name,'code':'DUPLICATE_TAG_ACROSS_NATIVE_GROUPS'})
            for device in owners:device['design_instance_count']=None
    for d in devices:
        if d['article']:by_article[d['article']].append(d)
    articles=[{'article':a,'design_instance_count':sum(d['design_instance_count'] for d in ds) if all(d['design_instance_count'] is not None for d in ds) else None,'representation_count':sum(d['representation_count'] for d in ds),'procurement_quantity':None} for a,ds in sorted(by_article.items())]
    channels={}
    for row in io:
        key=(row['native_group'] if row['native_group'] is not None else ('unassigned',row['native_handle']),row['address'].upper())
        if key in channels:
            previous=channels[key]
            if (previous['pin_name'],previous['pin_function'])!=(row['pin_name'],row['pin_function']):issues.append({'device':row['device'],'address':row['address'],'code':'AMBIGUOUS_NATIVE_PLC_CHANNEL'})
            previous['representation_count']+=1;previous['pages']=sorted(set(previous['pages']+[row['page']]))
        else:channels[key]={**{k:v for k,v in row.items() if k!='native_handle'},'representation_count':1,'pages':[row['page']]}
    return {'status':'PARTIAL' if issues else 'PASS','devices':devices,'articles':articles,'io':list(channels.values()),'issues':issues,'quantity_scope':'Native component groups are design instances; representation counts are not purchase quantities. Quantity, accessories, packaging and manufacturer selection are unverified.','native_formula_pages_updated':False,'procurement_quantities_verified':False}

def export(folder,snapshot):
    result=summarize(snapshot);data={'lists':snapshot['native_lists'],'tier':'fresh-native-generated-lists','source_sha256':snapshot['sha256'],'capture_scope':snapshot['capture_scope']}
    lists=folder/'native-lists';lists.mkdir(exist_ok=False);result['list_exports']=write_lists(lists,data)
    (folder/'design-inventory.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
    for name,rows,fields in [('design-devices',result['devices'],['native_group','names','article','type','representation_count','pages','design_instance_count','procurement_quantity']),('design-articles',result['articles'],['article','design_instance_count','representation_count','procurement_quantity']),('native-io-derived',result['io'],['device','address','pin_name','pin_function','page','pin_index'])]:
        with (folder/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f);writer.writerow(fields)
            for row in rows:writer.writerow([safe(json.dumps(row[k],ensure_ascii=False) if isinstance(row[k],list) else row[k]) if row[k] is not None else '' for k in fields])
    result['files']=[str(folder/'design-inventory.json'),*[str(folder/(name+'.csv')) for name in ('design-devices','design-articles','native-io-derived')]]
    result['source_sha256']=snapshot['sha256'];result['native_read_this_call']=True
    return result
