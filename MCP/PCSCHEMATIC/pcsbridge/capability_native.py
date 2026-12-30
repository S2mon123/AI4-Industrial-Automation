"""New V17 authoring paths. Invoked only by the owned STA worker."""
import hashlib,json
from pathlib import Path
from .errors import BridgeError
from .native import items,invoke_out

def save_json(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2),'utf8')
def native_text(page,x,y,value):
    text=page.Texts.AddXYZ(round(x*1000),round(y*1000),0,value)
    text.Font.Height=25;text.Font.Name='Arial';text.Color=0

def mechanical(adapter,plan,target,files=None):
    adapter.connect();adapter.cfg.writable()
    if target.exists():raise BridgeError('EXISTS','Native mechanical target already exists.')
    from .source_pages import open_page,group_for,preserved
    doc,page,before,page_index,devices,next_group=open_page(adapter,plan,files or {},target)
    try:
        native_text(page,15,280,plan['title'])
        native_text(page,15,256,'Native editable envelopes; not a certified mounting/clearance design')
        for index,row in enumerate(plan['items'],1):
            name='EA_MECH_P'+str(page_index)+'_'+str(index);names={str(t.Name).casefold() for t in items(doc.Drawing.LibTypes,5000)}
            while name.casefold() in names:name+='_'
            lib=doc.Drawing.LibTypes.Add(name);lib.SymbolType=14;lib.IsMechanical=row['kind']=='catalog_envelope';lib.IsElectrical=False
            width,height=row['dimensions_mm'];line=lib.Lines.Add();line.IsElectrical=False
            for x,y in [(0,0),(width,0),(width,height),(0,height),(0,0)]:line.AddPointXYZ(round(x*1000),round(y*1000),0)
            if row['kind']=='teaching_rail':
                for y in (height*.25,height*.75):
                    line=lib.Lines.Add();line.IsElectrical=False
                    line.AddPointXYZ(0,round(y*1000),0);line.AddPointXYZ(round(width*1000),round(y*1000),0)
            group,next_group=group_for(row['tag'],row.get('article',''),row.get('type',''),devices,next_group,row.get('bind_existing',False))
            obj=page.Symbols.Add(lib);obj.SymbolTexts.NameText.Value=row['tag'];obj.ComponentGroupNo=group
            obj.SetPosition(*(round(x*1000) for x in row['position_mm']),0);obj.Rotation=row['rotation'];obj.ScaleFactor=row['scale']
            for field in ('NameText','TypeText','ArticleText','FunctionText'):getattr(obj.SymbolTexts,field).Visible=False
            if row.get('article'):
                obj.SymbolTexts.ArticleText.Value=row['article'];obj.SymbolTexts.TypeText.Value=row['type']
            obj.ApplicationDataWriteString('EngiAxisMechanical','Provenance',json.dumps(row,ensure_ascii=False,sort_keys=True))
            obj.ApplicationDataWriteString('EngiAxisMechanical','Role','physical-representation' if row['kind']=='catalog_envelope' else 'layout-aid')
            native_text(page,row['position_mm'][0],row['position_mm'][1]-5,row['tag']+' '+str(width)+' x '+str(height)+' mm')
        doc.SaveAs(str(target))
    finally:doc.Close(False,'')
    doc=adapter._open(target);checks=[]
    try:
        snapshot=adapter._inventory(doc,target,True)
        for row,obj in zip(plan['items'],items(doc.Drawing.Pages.Item(page_index-1).Symbols,100)):
            xys=[invoke_out(p,'GetPosition',[3]*3)[:2] for line in items(obj.LibType.Lines) for p in items(line.Points)]
            actual_dims=[(max(p[i] for p in xys)-min(p[i] for p in xys))/1000 for i in (0,1)]
            actual_position=[x/1000 for x in invoke_out(obj,'GetPosition',[3]*3)[:2]]
            check={'tag':str(obj.FullName),'article':str(obj.SymbolTexts.ArticleText.Value),'type':str(obj.SymbolTexts.TypeText.Value),'native_group':int(obj.ComponentGroupNo),'native_mechanical':bool(obj.LibType.IsMechanical),'native_electrical':bool(obj.LibType.IsElectrical),'dimensions_mm':actual_dims,'position_mm':actual_position,'scale':float(obj.ScaleFactor),'rotation':int(obj.Rotation),'provenance':obj.ApplicationDataReadString('EngiAxisMechanical','Provenance','')}
            check['status']='PASS' if check['tag']==row['tag'] and check['article']==row.get('article','') and check['type']==row.get('type','') and check['native_group']>0 and check['native_mechanical']==(row['kind']=='catalog_envelope') and not check['native_electrical'] and actual_dims==[round(v*1000)/1000 for v in row['dimensions_mm']] and actual_position==[round(v*1000)/1000 for v in row['position_mm']] and abs(check['scale']-row['scale'])<1e-6 and check['rotation']==row['rotation'] and json.loads(check['provenance'])==row else 'FAIL'
            checks.append(check)
        if len(checks)!=len(plan['items']):raise BridgeError('READBACK_MISMATCH','Mechanical object count changed.')
    finally:doc.Close(False,'')
    save_json(target.parent/'native-mechanical-readback.json',snapshot)
    guard=preserved(before,snapshot)
    result={'status':'PASS' if all(x['status']=='PASS' for x in checks) and guard['original_pages_preserved'] else 'FAIL','file':str(target),'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'reopened':True,'checks':checks,'target_page':page_index,'source_preservation':guard,'scope':'Native editable mechanical envelopes and teaching rails. IsMechanical is native parts-list inclusion: teaching rails are editable symbols excluded from material lists. No certified mounting/clearance design is inferred.','procurement_quantities_verified':False}
    save_json(target.parent/'mechanical-verification.json',result);return result

def pneumatic(adapter,plan,files,target):
    adapter.connect();adapter.cfg.writable()
    if target.exists():raise BridgeError('EXISTS','Native pneumatic target already exists.')
    from .source_pages import open_page,group_for,preserved
    doc,page,before,page_index,devices,next_group=open_page(adapter,plan,files,target)
    placed={};routes=[];pins={};assemblies={};composed={};control_refs={}
    try:
        native_text(page,15,280,plan['title'])
        native_text(page,15,256,'IECPNEU native ports and conducting paths; no fluid/spool simulation')
        for index,row in enumerate(plan['symbols'],1):
            with (target.parent/'source-page-progress.jsonl').open('a',encoding='utf8') as log:log.write(json.dumps({'stage':'pneumatic-symbol','id':row['id']})+'\n')
            if row.get('assembly'):
                from .pneumatic_assembly import compose
                if row['assembly']['profile'] not in composed:
                    composed[row['assembly']['profile']]=compose(adapter,doc,Path(files[row['id']]),{role:Path(files['assembly:'+row['id']+':'+role]) for role in ('spring','solenoid')})
                lib,assembly=composed[row['assembly']['profile']];assemblies[row['id']]=assembly
            else:lib=adapter._load_library(doc,Path(files[row['id']]))
            obj=page.Symbols.Add(lib);obj.SymbolTexts.NameText.Value=row['name']
            group,next_group=group_for(row['name'],'','',devices,next_group,row.get('bind_existing',False))
            obj.ComponentGroupNo=group;obj.SetPosition(*(round(v*1000) for v in row['position_mm']),0);obj.Rotation=row.get('rotation',0)
            obj.ScaleFactor=row.get('scale',1)
            obj.SymbolTexts.NameText.Rotation=0
            placed[row['id']]=obj
            if row['id'] in assemblies:
                obj.ApplicationDataWriteString('EngiAxisPneumatic','Assembly',json.dumps(assemblies[row['id']],sort_keys=True))
                x,y=row['position_mm'];scale=row.get('scale',1)
                obj.SymbolTexts.NameText.SetPosition(round((x-20*scale)*1000),round((y+8*scale)*1000),0)
                obj.SymbolTexts.NameText.Font.Height=20;obj.SymbolTexts.NameText.Font.Name='Arial'
                if row['assembly'].get('coil_tag'):native_text(page,x+26*scale,y+8*scale,row['assembly']['coil_tag'])
                if before is not None and row['assembly'].get('coil_tag'):
                    tag=row['assembly']['coil_tag'];views=devices.get(tag,[]);groups={v['component_group'] for v in views}
                    if len(groups)!=1 or min(groups)<=0 or not any(v['symbol_type'] in (0,3) and len(v['pins'])==2 and all(p['electrical'] for p in v['pins']) for v in views):raise BridgeError('DEVICE_BINDING_REQUIRED','The source must contain one unambiguous native two-conducting-pin coil device for this logical control reference.',details={'tag':tag})
                    control_refs[row['id']]={'coil_tag':tag,'native_component_group':next(iter(groups)),'source_identity_verified':True,'scope':'Logical actuator reference, not a native cross-domain wire or fluid simulation.'}
                    obj.ApplicationDataWriteString('EngiAxisPneumatic','ControlReference',json.dumps(control_refs[row['id']],sort_keys=True))
                if row.get('rotation',0)==0:
                    for port in items(obj.Connections,20):
                        px,py,_=[v/1000 for v in invoke_out(port,'GetPosition',[3]*3)]
                        native_text(page,px-3 if py>y else px+2,py+2,str(port.PinName))
            if 'name_text_mm' in row:
                label=obj.SymbolTexts.NameText;identity=str(obj.FullName)
                label.SetPosition(*(round(v*1000) for v in row['name_text_mm']),0);label.Rotation=0;label.Font.Name='Arial';label.Font.Height=20
                if str(obj.FullName)!=identity:raise BridgeError('READBACK_MISMATCH','Pneumatic label positioning altered native device identity.')
            for i,port in enumerate(items(obj.Connections,2048)):
                if port.IsElectrical:pins[(row['id'],i)]=tuple(invoke_out(port,'GetPosition',[3]*3))
        def endpoint(item):
            obj=placed[item['symbol_id']]
            if item['pin']>=int(obj.Connections.Count):raise BridgeError('PIN_MAP_MISMATCH','Native pneumatic port index is absent.')
            port=obj.Connections.Item(item['pin'])
            if str(port.PinName)!=item['expected_name'] or not bool(port.IsElectrical):raise BridgeError('PIN_MAP_MISMATCH','Native pneumatic port name/connection flag differs from reviewed source.')
            return (item['symbol_id'],item['pin'])
        # Route nets are derived solely from declared port pairs, never geometry.
        parent={}
        def root(key):
            parent.setdefault(key,key)
            if parent[key]!=key:parent[key]=root(parent[key])
            return parent[key]
        for row in plan['connections']:
            a,b=endpoint(row['from']),endpoint(row['to']);parent[root(a)]=root(b)
        for row in plan['isolated_pairs']:
            a,b=endpoint(row['from']),endpoint(row['to'])
            if root(a)==root(b):raise BridgeError('INVALID_PLAN','Declared isolation conflicts with route topology.')
        for row in plan['connections']:
            a,b=endpoint(row['from']),endpoint(row['to']);points=[pins[a],*[(round(x*1000),round(y*1000),0) for x,y in row.get('via_mm',[])],pins[b]]
            routes.append({'id':row['id'],'page':str(page_index),'net_id':str(root(a)),'endpoints':[a,b],'points':points})
        if assemblies:
            native_text(page,15,248,'1=P supply; 2=A rod chamber; 4=B cap chamber; 3/5=separate exhausts. Generic valve, model pending.')
            native_text(page,15,242,'Spring return OFF:1->2,4->5. Solenoid ON:1->4,2->3. Design intent only; no fluid simulation.')
        from .routing import validate_routes
        issues=validate_routes(routes,pins,[])
        if issues:raise BridgeError('LAYOUT_CONFLICT','Pneumatic routes require orthogonal isolated paths with no undeclared port contacts/crossings.',details={'issues':issues})
        for route in routes:
            line=page.Lines.Add();line.IsElectrical=True
            for point in route['points']:line.AddPointXYZ(*point)
        with (target.parent/'source-page-progress.jsonl').open('a',encoding='utf8') as log:log.write(json.dumps({'stage':'save-native-pneumatic'})+'\n')
        doc.ActivePage=page;page.JoinConnectionsToCrossingLines();page.CreateJoins();doc.SaveAs(str(target))
    finally:doc.Close(False,'')
    snapshot=adapter.capture(target)
    save_json(target.parent/'native-pneumatic-readback.json',snapshot)
    # Use a preserved measurement COPY and native GetDataSymbol relationships.
    # The delivered gas diagram contains no measurement terminals.
    source_hash=hashlib.sha256(target.read_bytes()).hexdigest();byid={s['id']:s for s in plan['symbols']}
    def review_row(row):
        def end(e):
            s=byid[e['symbol_id']];return {'page':page_index,'name':s['name'],'position_mm':[round(v*1000)/1000 for v in s['position_mm']],'pin':e['pin']}
        return {'id':row['id'],'from':end(row['from']),'to':end(row['to'])}
    spec={'schema':'pcs-native-net-review-1','source':str(target),'source_sha256':source_hash,'connections':[review_row(r) for r in plan['connections']],'isolated_pairs':[review_row(r) for r in plan['isolated_pairs']]}
    save_json(target.parent/'pneumatic-review-intent.json',spec)
    from .net_review import prepare,finish
    folder=target.parent/'connectivity-evidence';folder.mkdir(exist_ok=False)
    stage=prepare(adapter,target,spec,folder)
    if stage['status']!='PASS':return {'status':'FAIL','preservation':stage,'file':str(target)}
    proof=finish(adapter,target,spec,folder,stage['stage_sha256'])
    # Position, orientation, complete pin identities must survive save/reopen.
    differences=[]
    for row in plan['symbols']:
        actual=[s for s in snapshot['pages'][page_index-1]['symbols'] if s['name']==row['name']]
        if len(actual)!=1 or actual[0]['position_mm'][:2]!=[round(v*1000)/1000 for v in row['position_mm']] or actual[0]['rotation']!=row.get('rotation',0) or abs(actual[0]['scale_factor']-row.get('scale',1))>1e-6:differences.append(row['id'])
        if 'name_text_mm' in row and (len(actual)!=1 or actual[0]['name_text_layout']['position_mm'][:2]!=[round(v*1000)/1000 for v in row['name_text_mm']] or actual[0]['name_text_layout']['rotation']!=0 or actual[0]['name_text_layout']['font']!='Arial' or actual[0]['name_text_layout']['height_mm']!=2):differences.append(row['id']+':LABEL_LAYOUT_CHANGED')
    actual_by_name={s['name']:s for s in snapshot['pages'][page_index-1]['symbols']}
    for row in plan['connections']+plan['isolated_pairs']:
        for role in ('from','to'):
            endpoint=row[role];symbol=byid[endpoint['symbol_id']];actual=actual_by_name.get(symbol['name'],{}).get('pins',[])
            if endpoint['pin']>=len(actual) or actual[endpoint['pin']]['name']!=endpoint['expected_name'] or not actual[endpoint['pin']]['electrical']:differences.append(row['id']+':'+role+':PORT_CHANGED')
    if assemblies:
        from .pneumatic_assembly import signature
        doc=adapter._open(target)
        try:
            for obj in items(doc.Drawing.Pages.Item(page_index-1).Symbols,100):
                sid=next((r['id'] for r in plan['symbols'] if r['name']==str(obj.FullName)),None)
                if sid in assemblies and signature(obj.LibType)!=assemblies[sid]['native_signature']:differences.append(sid+':COMPOSITE_GEOMETRY_STYLE_CHANGED')
        finally:doc.Close(False,'')
    result={'status':'FAIL' if differences else proof['status'],'file':str(target),'sha256':source_hash,'reopened':True,'connectivity':proof,'identity_differences':differences,'native_assets':[dict(r['asset'],native_load_verified=True) for r in plan['symbols']],'scope':'Native V17 IECPNEU port-to-port CAD connectivity only. The vendor names its generic conducting flag IsElectrical; no distinct fluid solver, pressure, flow, spool function or pneumatic safety verification is inferred.'}
    result['native_assemblies']=assemblies
    result['target_page']=page_index;result['logical_control_references']=control_refs
    result['source_preservation']=preserved(before,snapshot)
    if not result['source_preservation']['original_pages_preserved']:result['status']='FAIL'
    result['native_fluid_simulation_verified']=False
    save_json(target.parent/'pneumatic-verification.json',result);return result
