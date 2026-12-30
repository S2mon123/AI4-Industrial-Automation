"""Rebuild source-bound pages with actual V17 symbols, ports, lines and texts."""
import collections,copy,hashlib,json,math,time,re
from pathlib import Path
from .errors import BridgeError

SX=.85;SY=.85
def xy(x,y):return [round(20+SX*x,3),round(38+SY*(y-20),3)]
def stock_tag(f):return '-'+f['name'].split('+-',1)[-1].split(':',1)[0].lstrip('-')
def transform_fit(stock,desired):
    # Orthogonal rotations followed by independent body scale. All actual port
    # locations are set from the source-bound native audit and checked on reopen.
    if len(stock)<2:return (1,0,0,1,desired[0][0]-stock[0][0],desired[0][1]-stock[0][1]) if stock else (1,0,0,1,0,0)
    def fit(u,v,fallback):
        mu=sum(u)/len(u);mv=sum(v)/len(v);variance=sum((x-mu)**2 for x in u)
        scale=sum((x-mu)*(y-mv) for x,y in zip(u,v))/variance if variance else fallback
        return scale,mv-scale*mu
    solutions=[]
    for rot in range(4):
        def turn(x,y):return [(x,y),(-y,x),(-x,-y),(y,-x)][rot]
        points=[turn(*p) for p in stock];ax=[x for x,y in points];ay=[y for x,y in points];bx=[x for x,y in desired];by=[y for x,y in desired]
        fx,tx=fit(ax,bx,1);fy,ty=fit(ay,by,1)
        if len(set(ax))==1:fx=fy
        if len(set(ay))==1:fy=fx
        fx,tx=fit(ax,bx,fx);fy,ty=fit(ay,by,fy)
        if fx<=0 or fy<=0:continue
        error=sum((fx*x+tx-u)**2+(fy*y+ty-v)**2 for (x,y),(u,v) in zip(points,desired))
        solutions.append((error+.0001*(fx-fy)**2,rot,fx,fy,tx,ty))
    if not solutions:return (1,0,0,1,0,0)
    _,rot,fx,fy,tx,ty=min(solutions)
    return [(fx,0,0,fy,tx,ty),(0,-fx,fy,0,tx,ty),(-fx,0,0,-fy,tx,ty),(0,fx,-fy,0,tx,ty)][rot]

def build(adapter,spec,files,target):
    import pythoncom
    from .native import items,invoke_out
    from .text_layout import apply
    audit=json.loads(Path(files['audit']).read_text('utf8'));graphics=json.loads(Path(files['graphics']).read_text('utf8'));design=json.loads(Path(files['design']).read_text('utf8'));vectors=json.loads(Path(files['vectors']).read_text('utf8'))
    chosen=set(spec['pages']);all_functions={f['object_id']:f for p in audit['pages'] for f in p['function_details']};source_pages={f['object_id']:int(p['page'].lstrip('/')) for p in audit['pages'] for f in p['function_details']}
    # Stock single-phase motor has two power ports. Its separately represented
    # source PE is a genuine native connection-point symbol in the same device.
    # The extra representation is explicit, never a fabricated manufacturer pin.
    original_function_count=len(all_functions);port_aliases=[]
    for fid,original in list(all_functions.items()):
        if original['symbol']=='M2W_VE' and len(original['pin_geometry'])==3:
            base=copy.deepcopy(original);base['pin_geometry']=base['pin_geometry'][:2];base['native_pins']=base['native_pins'][:2];all_functions[fid]=base
            alias=copy.deepcopy(original);alias_id=1000000+fid;alias.update(object_id=alias_id,symbol='DCP',visible_name='')
            alias['pin_geometry']=[{**alias['pin_geometry'][2],'index':0}];alias['native_pins']=[{**alias['native_pins'][2],'index':0}]
            alias['location']={'x':original['location']['x']+alias['pin_geometry'][0]['x'],'y':original['location']['y']+alias['pin_geometry'][0]['y']}
            alias['pin_geometry'][0].update(x=0,y=0)
            all_functions[alias_id]=alias;source_pages[alias_id]=source_pages[fid]
            for edge in audit['placed_edges']:
                for side in ('start','end'):
                    if edge[side+'_object_id']==fid and edge[side+'_index']==2:edge[side+'_object_id']=alias_id;edge[side+'_index']=0
            port_aliases.append({'source_function':fid,'source_pin':2,'native_extra_representation':alias_id,'role':'separate source-bound PE port'})
    functions={i:f for i,f in all_functions.items() if source_pages[i] in chosen};page_data={int(p['page'].lstrip('/')):p for p in graphics['pages']};titles={int(p['number']):p['name'] for p in design['pages']}
    started=time.monotonic();progress_file=target.parent/'reference-progress.jsonl'
    def progress(stage,**args):
        with progress_file.open('a',encoding='utf8') as f:f.write(json.dumps({'stage':stage,'elapsed':round(time.monotonic()-started,2),**args},ensure_ascii=False)+'\n')
    progress('connect');adapter.connect();adapter.cfg.writable();doc=adapter._new('',target)
    placed={};expected={};pages={};routes=[];asset_evidence=[];mechanical_expected=[];portal_cache={}
    parent={}
    def net_root(node):
        parent.setdefault(node,node)
        if parent[node]!=node:parent[node]=net_root(parent[node])
        return parent[node]
    for e in audit['placed_edges']:
        a=(e['start_object_id'],e['start_index']);b=(e['end_object_id'],e['end_index']);parent[net_root(a)]=net_root(b)
    net_names={root:'EA_R'+str(i+1) for i,root in enumerate(sorted({net_root(k) for k in list(parent)}))}
    tags={tag:i+1 for i,tag in enumerate(sorted({stock_tag(f) for f in functions.values()}))}
    catalog_matches={}
    if files.get('catalog'):
        for result in json.loads(Path(files['catalog']).read_text('utf8')):
            rows=result.get('response',{}).get('rows',[])
            if len(rows)==1:catalog_matches[result['model']]=rows[0]
    part_by_tag={p['tag']:p for p in design.get('client_design_selection',{}).get('parts',[])}
    source_pin_sets=collections.defaultdict(set)
    for f in all_functions.values():
        if f['symbol'] not in ('X','DC','PLCC','TDEF'):
            for pin in f['native_pins']:
                name=pin.get('display_designation') or pin['designation']
                if name:source_pin_sets[stock_tag(f).lstrip('-')].add(name.split('/')[0])
    catalog_assignments={};catalog_conflicts=[]
    for tag,part in part_by_tag.items():
        record=catalog_matches.get(part.get('part_number'))
        if not record:continue
        pins={p.strip().split('/')[0] for p in re.split('[,;]',record.get('PINDATA','')) if p.strip()}
        if source_pin_sets.get(tag,set())<=pins:catalog_assignments[tag]=record
        else:catalog_conflicts.append({'tag':tag,'model':part['part_number'],'source_pin_labels':sorted(source_pin_sets[tag]),'catalog_pin_labels':sorted(pins),'status':'BLOCKED','reason':'Reference pin labels are not the selected manufacturer catalog labels; article assignment refused.'})
    def text(page,x,y,value,height=2.2,origin=0,rotation=0,color=0):
        if not value:return
        t=page.Texts.AddXYZ(round(x*1000),round(y*1000),0,str(value));t.Font.Height=round(height*10);t.Font.Name=spec['font'];t.Origin=origin;t.Rotation=rotation;t.Color=color
        return t
    def line(page,pts,electrical=False,width=180):
        result=page.Lines.Add();result.IsElectrical=electrical;result.PenWidth=width;result.Color=0
        for x,y in pts:result.AddPointXYZ(round(x*1000),round(y*1000),0)
        return result
    def arc(page,x,y,r,start=0,end=3600):
        a=page.Arcs.AddXYZ(round(x*1000),round(y*1000),0,round(r*1000),start,end or 3600);a.PenWidth=180;a.Color=0
    try:
        doc.Drawing.Title='EPLAN正反转案例 - PCSCHEMATIC原生还原'
        if spec['font'] not in set(adapter.app.AvailableFonts):raise BridgeError('FONT_UNAVAILABLE','The explicitly configured private native font is absent.')
        for pi,number in enumerate(sorted(chosen)):
            progress('page',page=number)
            p=doc.Drawing.Pages.Item(0) if pi==0 else doc.Drawing.Pages.Add(0,'');p.PageNumber=str(number);p.Title=titles[number];pages[number]=p
            # This reference uses the source's ten-column editable frame. Suppress
            # the blank native page's extra eight-column printed reference grid.
            p.PageReference.HorisontalReference.Active=False
            p.PageReference.VerticalReference.Active=False
            # Native editable frame and metadata; all source content stays inside it.
            line(p,[(7,10),(412,10),(412,270),(7,270),(7,10)],width=350)
            line(p,[(7,35),(412,35)]);line(p,[(7,265),(412,265)])
            for x in (7,47,87,127,167,207,247,287,327,367,412):line(p,[(x,265),(x,270)])
            for i in range(10):text(p,27+i*40,266,str(i),1.8,origin=1)
            line(p,[(7,22),(412,22)]);line(p,[(7,16),(412,16)])
            for x in (110,240,350,385):line(p,[(x,10),(x,35)])
            text(p,10,26,'EngiAxis | PCSCHEMATIC V17',2.4)
            text(p,112,26,titles[number],2.5)
            text(p,10,17.5,'项目：PLC 控制电机正反转',2)
            text(p,112,17.5,'原生还原参考：EPLAN 24 页案例',2)
            text(p,242,26,'离线教学 / 待用户审阅',2.2)
            text(p,242,17.5,'型号、额定值和安全条件沿用参考边界',1.8)
            text(p,352,26,'页码',2);text(p,387,26,str(number)+'/24',2)
            text(p,352,17.5,'修订',2);text(p,387,17.5,spec['revision'],2)
            for g in page_data[number]['graphics']:
                kind=g.get('kind');x,y=xy(g.get('x',0),g.get('y',0))
                if number==22 and g['id'] in {v['rect_id'] for v in vectors.get('mechanical',[])}:continue
                if kind=='text':
                    h=vectors['text_heights'].get(str(g['id']),2.2)*SY*.75
                    text(p,x,y,g['text'],max(.9,min(h,4)))
                elif kind in ('rect','line'):
                    a=xy(g['x1'],g['y1']);b=xy(g['x2'],g['y2'])
                    line(p,[a,[b[0],a[1]],b,[a[0],b[1]],a] if kind=='rect' else [a,b])
                elif kind=='arc':arc(p,x,y,g['radius']*SY,round(g.get('start_angle',0)*10),round(g.get('end_angle',0)*10))
            for f in [f for f in functions.values() if source_pages[f['object_id']]==number]:
                fid=f['object_id'];kind=f['symbol'];x,y=xy(f['location']['x'],f['location']['y']);tag=stock_tag(f)
                if kind in ('DC','PLCC','TDEF'):
                    box=vectors['boxes'].get(str(fid));lib=doc.Drawing.LibTypes.Add('EA_REFERENCE_BODY_'+str(fid));lib.SymbolType=12 if kind=='PLCC' else 0
                    if box:
                        l,b,r,t=box;a=xy(l,b);z=xy(r,t);body_line=line(lib,[[a[0]-x,a[1]-y],[z[0]-x,a[1]-y],[z[0]-x,z[1]-y],[a[0]-x,z[1]-y],[a[0]-x,a[1]-y]])
                        if kind=='PLCC':body_line.LineStyle=1
                    s=p.Symbols.Add(lib);s.SetPosition(round(x*1000),round(y*1000),0)
                else:
                    asset=spec['assets'][kind]
                    symbol_folder=target.parent/'stock-symbols';symbol_folder.mkdir(exist_ok=True)
                    symbol_copy=symbol_folder/(str(fid)+'-'+Path(files['asset:'+kind]).name)
                    symbol_copy.write_bytes(Path(files['asset:'+kind]).read_bytes())
                    lib=adapter._load_library(doc,symbol_copy)
                    native_connections=items(lib.Connections);source_geometry=sorted(f['pin_geometry'],key=lambda a:a['index'])
                    if len(source_geometry)!=len(native_connections):raise BridgeError('PIN_MAP_MISMATCH','Selected native stock pin count differs from the source representation.',details={'function':fid,'kind':kind,'native':len(native_connections),'source':len(source_geometry)})
                    stock=[tuple(v/1000 for v in invoke_out(c,'GetPosition',[pythoncom.VT_I4]*3)[:2]) for c in native_connections]
                    desired=[(v['x']*SX,v['y']*SY) for v in source_geometry]
                    a,b,c,d,tx,ty=transform_fit(stock,desired)
                    pole_columns=sorted({p[0] for p in stock}) if kind in ('Q3','FA2','FA3','FA4') and abs(b)+abs(c)<.00001 else []
                    def tr(x,y):
                        if len(pole_columns)>1:
                            column=min(pole_columns,key=lambda value:abs(value-x))
                            return (a*column+tx+(x-column)*abs(d),d*y+ty)
                        return (a*x+b*y+tx,c*x+d*y+ty)
                    for obj in items(lib.Lines):
                        for pt in items(obj.Points):
                            px,py,_=invoke_out(pt,'GetPosition',[pythoncom.VT_I4]*3);qx,qy=tr(px/1000,py/1000);pt.SetPosition(round(qx*1000),round(qy*1000),0)
                    for obj in items(lib.Arcs):
                        px,py,_=invoke_out(obj,'GetPosition',[pythoncom.VT_I4]*3);qx,qy=tr(px/1000,py/1000);obj.SetPosition(round(qx*1000),round(qy*1000),0)
                        # Keep factory circles circular; their size follows the vertical symbol pitch.
                        obj.Radius=max(1,round(int(obj.Radius)*(abs(d) if pole_columns else math.sqrt(abs(a*d-b*c)))))
                    for i,(port,pos) in enumerate(zip(native_connections,desired)):port.SetPosition(round(pos[0]*1000),round(pos[1]*1000),0)
                    s=p.Symbols.Add(lib);s.SetPosition(round(x*1000),round(y*1000),0)
                    # Each function uses a unique immutable source SYM snapshot;
                    # stock-derived glyph changes stay inside this new native document.
                    asset_evidence.append({'source_function':fid,'stock':asset['vendor_relative'],'stock_sha256':asset['sha256'],'pin_geometry_source':'hash-bound native reference audit','manufacturer_macro':False})
                s.SymbolTexts.NameText.Value=tag;s.ComponentGroupNo=tags[tag];s.WithReference=False
                if tag.lstrip('-') in catalog_assignments:
                    record=catalog_assignments[tag.lstrip('-')];s.SymbolTexts.TypeText.Value=record['TYPE'];s.SymbolTexts.ArticleText.Value=record['EANNUMBER']
                if kind=='X':s.ComponentPosNo=int(f['terminal_number'])
                for name in ('NameText','TypeText','ArticleText','FunctionText'):
                    getattr(s.SymbolTexts,name).Visible=False
                if kind in ('DCP','PLCCP'):s.SymbolType1=12 if kind=='PLCCP' else 0
                native_pins=items(s.Connections);expected_pins=[]
                for i,port in enumerate(native_pins):
                    source_pin=next(p for p in f['native_pins'] if p['index']==i);name=source_pin.get('display_designation') or source_pin['designation']
                    if kind=='X':name=f['terminal_number'] or str(i+1)
                    port.PinName=name;expected_pins.append({'index':i,'name':name,'position_mm':[round(v/1000,3) for v in invoke_out(port,'GetPosition',[pythoncom.VT_I4]*3)]})
                    if f.get('plc_address') and port.ConnectionTexts.FunctionText is not None:port.ConnectionTexts.FunctionText.Value=f['plc_address']
                    for pname in ('NameText','FunctionText','LabelText','DesignationText'):
                        try:getattr(port.ConnectionTexts,pname).Visible=False
                        except AttributeError:pass
                s.ApplicationDataWriteString('EngiAxisReference','SourceFunctionId',str(fid))
                placed[fid]=s;expected[fid]={'tag':tag,'page':number,'x_mm':x,'y_mm':y,'pins':expected_pins,'handle':int(s.Handle)}
                if tag.lstrip('-') in catalog_assignments:
                    expected[fid]['catalog_type']=catalog_assignments[tag.lstrip('-')]['TYPE'];expected[fid]['catalog_article']=catalog_assignments[tag.lstrip('-')]['EANNUMBER']
                if kind=='X':
                    if f['visible_name']:text(p,x-1,y+3.2,f['visible_name'],2.1,origin=2)
                    text(p,x+1.5,y-.3,f['terminal_number'],1.7)
                elif kind in ('DCP','PLCCP'):
                    if native_pins:
                        pin=expected_pins[0];px,py=pin['position_mm'][:2];direction=f['pin_geometry'][0]['direction']
                        arc(p,px,py,.55)
                        label=(tag.lstrip('-')+':'+pin['name']) if kind=='DCP' else pin['name']
                        text(p,px+1.2,py+1.2 if kind=='PLCCP' else py-2,label if kind=='DCP' else pin['name'],1.35)
                        if f.get('plc_address'):text(p,px-6,py-3.5,f['plc_address'],1.55)
                else:
                    text(p,x-4,y,tag.lstrip('-'),1.8,origin=2)
                    for i,pin in enumerate(expected_pins):
                        px,py=pin['position_mm'][:2]
                        if kind not in ('DC','PLCC','TDEF'):text(p,px+1.2,py-.4,pin['name'],1.35)
            if number==22:
                for item in vectors.get('mechanical',[]):
                    tag='-'+item['tag'];dims=item['source_dimensions'];width,height=dims['width'],dims['height'];box=item['box']
                    lib=doc.Drawing.LibTypes.Add('EA_MECHANICAL_'+item['tag']);lib.SymbolType=14;lib.IsMechanical=True
                    line(lib,[(0,0),(width,0),(width,height),(0,height),(0,0)])
                    obj=p.Symbols.Add(lib);origin=xy(box[0],box[1]);obj.SetPosition(round(origin[0]*1000),round(origin[1]*1000),0);obj.ScaleFactor=.28*SX;obj.SymbolTexts.NameText.Value=tag
                    if item['tag'] in catalog_assignments:
                        record=catalog_assignments[item['tag']];obj.SymbolTexts.TypeText.Value=record['TYPE'];obj.SymbolTexts.ArticleText.Value=record['EANNUMBER']
                    if tag in tags:obj.ComponentGroupNo=tags[tag]
                    for field in ('NameText','ArticleText','TypeText','FunctionText'):getattr(obj.SymbolTexts,field).Visible=False
                    obj.ApplicationDataWriteString('EngiAxisReference','MechanicalSource',str(item['rect_id']))
                    mechanical_expected.append({'tag':tag,'page':22,'position_mm':[*origin,0],'scale_factor':.28*SX,'width_mm':width,'height_mm':height,'source_rectangle':item['rect_id'],'native_library_mechanical':bool(lib.IsMechanical),'provenance':'source-selected dimension envelope; not a manufacturer 3D or mounting macro'})
        progress('routes')
        for edge in audit['placed_edges']:
            if edge['start_object_id'] not in functions and edge['end_object_id'] not in functions:continue
            fid_a,fid_b=edge['start_object_id'],edge['end_object_id'];ia,ib=edge['start_index'],edge['end_index']
            def endpoint(fid,index):
                if fid in expected:return expected[fid]['pins'][index]['position_mm'][:2]
                f=all_functions[fid];pin=next(p for p in f['pin_geometry'] if p['index']==index);return xy(f['location']['x']+pin['x'],f['location']['y']+pin['y'])
            pa,pb=source_pages[fid_a],source_pages[fid_b];a=endpoint(fid_a,ia);b=endpoint(fid_b,ib)
            route=vectors['routes'].get(str(edge['object_id']))
            if pa==pb and route and 'points' in route:
                pts=[xy(*v) for v in route['points']] if route else [a,b] if a[0]==b[0] or a[1]==b[1] else [a,[a[0],b[1]],b]
                pts[0]=a;pts[-1]=b;wire=line(pages[pa],pts,True);routes.append({'source_edge':edge['object_id'],'page':pa,'points_mm':pts})
            else:
                signal_library=adapter._load_library(doc,files['asset:SGSIGNAL'])
                for side,fid,index,page,pos in [('a',fid_a,ia,pa,a),('b',fid_b,ib,pb,b)]:
                    if page not in pages:continue
                    portal=route[side] if route else None
                    f=all_functions[fid];direction=next(p['direction'] for p in f['pin_geometry'] if p['index']==index)
                    dx,dy={'Up':(0,1),'Down':(0,-1),'Left':(-1,0),'Right':(1,0)}.get(direction,(0,1))
                    end=xy(*portal['point']) if portal else [pos[0]+dx*20,pos[1]+dy*20]
                    native_signal_name=net_names[net_root((fid,index))]
                    portal_key=(page,fid,index,*end)
                    if portal_key in portal_cache:
                        portal_cache[portal_key]['source_edges'].append(edge['object_id']);continue
                    signal=pages[page].Symbols.Add(signal_library);signal.SetPosition(round(end[0]*1000),round(end[1]*1000),0);signal.SymbolTexts.NameText.Value=native_signal_name;signal.WithReference=True
                    signal.Rotation={('Right'):0,('Up'):900,('Left'):1800,('Down'):2700}.get(direction,0)
                    signal.SymbolTexts.NameText.Visible=False
                    # The V17 signal object does not expose a valid TypeText setter.
                    # Keep its proven stock signal logic; draw its small arrow with
                    # native non-electrical primitives, independently of that logic.
                    perp=(-dy,dx);back=[end[0]-dx*1.8,end[1]-dy*1.8]
                    triangle=[end,[back[0]+perp[0]*.8,back[1]+perp[1]*.8],[back[0]-perp[0]*.8,back[1]-perp[1]*.8],end]
                    arrow=line(pages[page],triangle,False,100);arrow.IsFilled=True
                    pts=[pos,*([xy(*v) for v in portal.get('via',[])] if portal else []),end]
                    # Explicit orthogonal shape only; exact source PDF path when present.
                    if len(pts)==2 and pos[0]!=end[0] and pos[1]!=end[1]:pts.insert(1,[pos[0],end[1]])
                    line(pages[page],pts,True);record={'source_edge':edge['object_id'],'source_edges':[edge['object_id']],'page':page,'points_mm':pts,'portal':[int(signal.Handle),0],'signal_name':native_signal_name};routes.append(record);portal_cache[portal_key]=record
                    label=portal.get('label') if portal else None
                    text(pages[page],end[0]+1.5,end[1]+2.5,label or 'E'+str(edge['object_id']),1.5)
        for page in pages.values():page.JoinConnectionsToCrossingLines();page.CreateJoins()
        progress('save');doc.SaveAs(str(target))
    finally:doc.Close(False,'')
    progress('reopen')
    doc=adapter._open(target)
    try:
        from .native import symbol_row
        snapshot=adapter._inventory(doc,target,False)
        for number,p,row in zip(sorted(chosen),items(doc.Drawing.Pages,100),snapshot['pages']):
            progress('readback-page',page=number)
            native_symbols=items(p.Symbols,5000);row['symbols']=[symbol_row(s) for s in native_symbols]
            row['mechanical_symbols']=[{'handle':int(s.Handle),'scale_factor':float(s.ScaleFactor),'native_library_mechanical':bool(s.LibType.IsMechanical)} for s,row_symbol in zip(native_symbols,row['symbols']) if any(m['page']==number and m['tag']==row_symbol['name'] and m['position_mm']==row_symbol['position_mm'] for m in mechanical_expected)]
            row['texts']=[{'value':str(t.Value)} for t in items(p.Texts,5000)]
            row['native_text_count']=int(p.Texts.Count);row['native_arc_count']=int(p.Arcs.Count);row['lines']=[]
            for obj in items(p.Lines,10000):
                if obj.IsElectrical:
                    row['lines'].append({'handle':int(obj.Handle),'electrical':True,'points_mm':[[x/1000 for x in invoke_out(pt,'GetPosition',[pythoncom.VT_I4]*3)] for pt in items(obj.Points,1000)]})
            row['non_electrical_line_count']=int(p.Lines.Count)-len(row['lines'])
        cache={s['handle']:s for p in snapshot['pages'] for s in p['symbols']}
        snapshot['native_lists']=adapter._lists_document(doc,target,cache)['lists'];snapshot['capture_scope']='single-open-document'
        snapshot['capture_coverage']='Native symbol/pin details, electrical conductor coordinates, all native text values and graphic entity counts; non-electrical graphic coordinates reviewed in manufacturer PDF separately.'
    finally:doc.Close(False,'')
    differences=[]
    for number,p in zip(sorted(chosen),snapshot['pages']):
        if p['number']!=str(number) or p['title']!=titles[number]:differences.append({'page':number,'code':'PAGE_CHANGED'})
        for fid,exp in expected.items():
            if exp['page']!=number:continue
            rows=[s for s in p['symbols'] if s['name']==exp['tag'] and s['position_mm'][:2]==[exp['x_mm'],exp['y_mm']]]
            if len(rows)!=1:differences.append({'function':fid,'code':'SYMBOL_IDENTITY_CHANGED'});continue
            actual=rows[0];exp['reopened_handle']=actual['handle']
            if [(v['name'],v['position_mm']) for v in actual['pins']]!=[(v['name'],v['position_mm']) for v in exp['pins']]:differences.append({'function':fid,'code':'PIN_CHANGED'})
            if exp.get('catalog_type') and (actual['type'],actual['article'])!=(exp['catalog_type'],exp['catalog_article']):differences.append({'function':fid,'code':'CATALOG_METADATA_CHANGED'})
        for g in page_data[number]['graphics']:
            if g.get('kind')=='text' and not any(t['value']==g['text'] for t in p['texts']):differences.append({'source_text':g['id'],'code':'NATIVE_TEXT_NOT_PERSISTED'})
        for mech in [v for v in mechanical_expected if v['page']==number]:
            matches=[s for s in p['symbols'] if s['name']==mech['tag'] and s['position_mm']==mech['position_mm']]
            if len(matches)!=1:differences.append({'mechanical':mech['tag'],'code':'MECHANICAL_REPRESENTATION_CHANGED'})
            else:
                record=next((v for v in p['mechanical_symbols'] if v['handle']==matches[0]['handle']),{})
                if not record.get('native_library_mechanical') or abs(record.get('scale_factor',0)-mech['scale_factor'])>.000001:differences.append({'mechanical':mech['tag'],'code':'MECHANICAL_TYPE_OR_SCALE_CHANGED'})
    if differences:raise BridgeError('READBACK_MISMATCH','Native reference reconstruction differs after reopening.',details={'differences':differences})
    snapshot.update(source_expected=expected,stock_symbol_evidence=asset_evidence,native_routes=routes,mechanical_representations=mechanical_expected,catalog_assignments=catalog_assignments,catalog_pin_conflicts=catalog_conflicts,
        reconstruction={'status':'PASS','pages':len(pages),'source_document_functions':original_function_count,'source_functions_rebuilt':sum(1 for k in functions if k<1000000),'native_representations':len(functions),'extra_source_port_representations':port_aliases,'reopened':True,'tier':'native-reference-reconstruction'},
        connection_verification={'status':'PARTIAL','native_connectivity_verified':False,'reason':'This host blocks IPCsLists2/CreateConnectionList and IPCsSymbol2/IsMetaconnected with TYPE_E_CANTLOADLIBRARY. Native terminal/cable rows are retained; unproven direct pairs are not inferred from wire geometry.'})
    (target.parent/'native-reference-readback.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),'utf8')
    from .exports import write_lists
    listing=target.parent/'lists';listing.mkdir();snapshot['list_exports']=write_lists(listing,{'lists':snapshot['native_lists'],'tier':'native-generated-lists','source_sha256':snapshot['sha256']})
    progress('complete')
    return {'status':'PARTIAL','file':str(target),'sha256':snapshot['sha256'],'reconstruction':snapshot['reconstruction'],'connection_verification':snapshot['connection_verification'],'list_exports':snapshot['list_exports'],'readback_file':str(target.parent/'native-reference-readback.json')}
