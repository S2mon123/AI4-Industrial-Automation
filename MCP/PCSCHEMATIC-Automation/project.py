"""Read-only V20 record walker. Never resolve embedded file or macro paths."""
import re,math,collections,hashlib
from pathlib import PureWindowsPath

def key(v):return PureWindowsPath(v).name.casefold()

def parse(raw):
    if len(raw)>24000000:raise ValueError('size limit')
    records=raw.decode('utf-8-sig').splitlines()
    if not records or not records[0].startswith('.PCsCADProject ') or 'V20.' not in records[0]:raise ValueError('expected V20 text PRO')
    defs={}
    pages=[]
    group=None
    for i,line in enumerate(records,1):
        if not line.startswith('.'):continue
        if len(line)>16384:raise ValueError('record limit')
        a=[x[1:-1] if x[0] in "'\"" else x for x in re.findall(r"""'[^']*'|"[^"]*"|\S+""",line)]
        if a[0]=='.PCsCADSymbol':
            group=[]
            defs.setdefault(key(a[1]),[]).append((a[1].casefold(),group))
        elif a[0]=='.PageNo':
            group=[]
            pages.append(dict(number=a[1],title='',records=group,header=a))
        elif group is not None:
            if a[0]=='.Title' and pages:pages[-1]['title']=a[1]
            group.append((i,a))
    if not 1<=len(pages)<=250:raise ValueError('page count')
    return dict(sha256=hashlib.sha256(raw).hexdigest(),defs=defs,pages=pages)

def strokes(project,index):
    if not 1<=index<=len(project['pages']):raise ValueError('page range')
    page=project['pages'][index-1]
    out=[]
    issues=[]
    components=[]
    def walk(records,ref=0,dx=0,dy=0,ang=0,scale=1,layer=0,flip=1,head=False,variant=0):
        c,s=math.cos(math.radians(ang)),math.sin(math.radians(ang))
        def xy(a,b):
            x,y=float(a)*scale,float(b)*scale*flip
            return (round((dx+x*c-y*s)/1000,6),round((dy+x*s+y*c)/1000,6))
        def emit(kind,l,color,**data):
            if len(out)>=50000:raise ValueError('page limit')
            out.append(dict(kind=kind,layer=int(l) or int(layer),color=int(color),record=i,instance=ref,**data))
        last=None
        for idx,(i,a) in enumerate(records):
            t=a[0]
            if t in ('.com','.Pagehead') and not ref:
                components.append(dict(record=i,symbol=key(a[1]),position=xy(a[3],a[4]),angle=float(a[6])/10,scale=float(a[10])))
                choices=project['defs'].get(key(a[1]),[])
                if len(choices)>1:choices=[z for z in choices if z[0]==a[1].casefold()]
                if len(choices)!=1:issues.append([i,'unresolved',key(a[1])]);continue
                block=choices[0][1]
                pins=[]
                for j in range(idx+1,len(records)):
                    v=records[j][1]
                    if v[0] in ('.com','.Pagehead','.end'):break
                    if v[0]=='.con':pins.append((float(v[2]),float(v[3])))
                local=[(float(v[2]),float(v[3])) for _,v in block if v[0]=='.con']
                if len(local)*len(pins)>100000:raise ValueError('pin budget')
                def score(rot,mirror):
                    co=math.cos(math.radians(rot))*float(a[10])
                    si=math.sin(math.radians(rot))*float(a[10])
                    return sum(any(math.dist((float(a[3])+x*co-y*si*mirror,float(a[4])+x*si+y*co*mirror),pt)<2 for pt in pins) for x,y in local)
                angle=float(a[6])/10
                result,rot,mirror=max([(score(r,m),r,m) for m in (1,-1) for r in (angle,-angle)],key=lambda x:x[0])
                if key(a[1])=='cable1.sym' and pins and local==[(10000.,0.)]:
                    # Flexible symbol. Retain tip overhang and move the flagged endpoint only.
                    vx,vy=math.cos(math.radians(rot)),math.sin(math.radians(rot))
                    offsets=[(x-float(a[3]),y-float(a[4])) for x,y in pins]
                    along=[x*vx+y*vy for x,y in offsets]
                    if min(along)>=0 and all(abs(x*vy-y*vx)<2 for x,y in offsets):
                        length=max(along)/float(a[10])+2500
                        block=[(j,(v[:2]+[str(length)]+v[3:]) if v[:3]==['.Point','96','12500'] else v) for j,v in block]
                        components[-1].update(cable_anchors=pins,derived_extension=length)
                components[-1].update(used_angle=rot,mirror=mirror,pins=len(pins),matched=result)
                walk(block,i,float(a[3]),float(a[4]),rot,float(a[10]),a[7],mirror,t=='.Pagehead',int(a[13]))
            elif t=='.polyline':style=a;last=None
            elif t=='.Point':
                point=xy(a[2],a[3])
                if last is not None and point!=last and (not ref or int(style[11]) in (0,variant)):emit('line',style[5],style[6],start=last,end=point,width=float(style[8])*scale/1000,pattern=style[7])
                last=point
            elif t=='.arc':
                if ref and int(a[13]) not in (0,variant):continue
                emit('circle' if abs(int(a[9])-int(a[8]))==3600 else 'arc',a[5],a[6],center=xy(a[2],a[3]),radius=float(a[7])*scale/1000,start_angle=flip*float(a[8 if flip==1 else 9])/10+ang,end_angle=flip*float(a[9 if flip==1 else 8])/10+ang,width=float(a[10])*scale/1000)
            elif t=='.Text' or (not ref and t in ('.Name','.Typ','.PinName','.SignalRef','.Lname','.SingleRef')):
                if not a[1] or len(a)<12:continue
                if ref and not head and len(a)>17 and int(a[17]) not in (0,variant):continue
                emit('text',a[5],a[6],value=a[1],position=xy(a[2],a[3]),height=max(.1,float(a[7])*scale/10),rotation=float(a[10])/10+ang,alignment=a[9],role=t,hidden=bool((int(a[11])&128) or (head and len(a)>17 and a[17]!="0")))
    walk(page['records'])
    return dict(page=index,number=page['number'],title=page['title'],entities=out,instances=components,issues=issues)

def summary(project):
    return dict(sha256=project['sha256'],symbol_definitions=sum(map(len,project['defs'].values())),pages=[dict(page=i,number=p['number'],title=p['title'],counts=dict(collections.Counter(a[0] for _,a in p['records']))) for i,p in enumerate(project['pages'],1)])

def draw(result):
    import ezdxf
    from ezdxf import zoom
    from ezdxf.enums import TextEntityAlignment as Align
    doc=ezdxf.new('R2010',units=4)
    doc.styles.add('PCS',font='simhei.ttf')
    m=doc.modelspace()
    for row in result['entities']:
        layer=('HIDDEN_' if row.get('hidden') else '')+'LAY_'+str(row['layer'])
        if layer not in doc.layers:doc.layers.add(layer)
        row['dxf_layer']=layer
        if row.get('hidden'):
            doc.layers.get(layer).off()
            doc.layers.get(layer).dxf.plot=0
        a=dict(layer=layer)
        v=row['color']
        if 0<v<=16777215:a['true_color']=((v&255)<<16)|(v&65280)|(v>>16)
        if 'width' in row:a['lineweight']=min([0,5,9,13,15,18,20,25,30,35,40,50,53,60,70,80,90,100,106,120,140,158,200,211],key=lambda x:abs(x-row['width']*100))
        k=row['kind']
        if k=='line':e=m.add_line(row['start'],row['end'],dxfattribs=a)
        elif k=='circle':e=m.add_circle(row['center'],row['radius'],dxfattribs=a)
        elif k=='arc':e=m.add_arc(row['center'],row['radius'],row['start_angle'],row['end_angle'],dxfattribs=a)
        else:
            e=m.add_text(row['value'],height=row['height'],rotation=row['rotation'],dxfattribs=dict(style='PCS',**a))
            e.set_placement(row['position'],align=[Align.LEFT,Align.CENTER,Align.RIGHT,Align.MIDDLE_LEFT,Align.MIDDLE_CENTER,Align.MIDDLE_RIGHT,Align.TOP_LEFT,Align.TOP_CENTER,Align.TOP_RIGHT][int(row['alignment'])%9])
        row['handle']=e.dxf.handle
    zoom.extents(m)
    return doc
