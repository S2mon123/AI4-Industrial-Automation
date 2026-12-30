"""Preflight the declared drawing envelope; never claims native paper/font verification."""
import math
from .errors import BridgeError
from .symbol_text import geometry

DEFAULT_AREA=[0,0,420,297]

def check(plan,cfg):
    issues=[];warnings=[];evidence=[];cache={};checked=0;areas={}
    def issue(code,page,**kw):issues.append({'code':code,'page':page,**kw})
    def inside(point,area):return area[0]-1e-6<=point[0]<=area[2]+1e-6 and area[1]-1e-6<=point[1]<=area[3]+1e-6
    for page in plan['pages']:
        area=page.get('drawing_area_mm',DEFAULT_AREA)
        if not isinstance(area,list) or len(area)!=4 or any(type(n) not in (int,float) or not math.isfinite(n) or abs(n)>10000 for n in area) or not area[0]<area[2] or not area[1]<area[3]:
            raise BridgeError('INVALID_PLAN','drawing_area_mm must be finite [xmin,ymin,xmax,ymax] in diagram world mm.')
        number=page['number'];areas[page.get('id',number)]=area;placed=[];centers={}
        for s in page.get('symbols',[]):
            xy=[s['x_mm'],s['y_mm']];checked+=1
            if not inside(xy,area):issue('SYMBOL_OUTSIDE_DRAWING_AREA',number,symbol=s['id'],position_mm=xy,area_mm=area)
            key=tuple(xy)
            if key in centers:issue('SYMBOLS_AT_SAME_POSITION',number,symbols=[centers[key],s['id']])
            centers[key]=s['id'];file=cfg.path(s['file'])
            if str(file) not in cache:
                raw=file.read_bytes()
                try:cache[str(file)]=geometry(raw)
                except BridgeError as e:
                    if e.code in ('RESOURCE_LIMIT','SYMBOL_GEOMETRY_UNSUPPORTED'):raise
                    cache[str(file)]={'bounds_mm':None,'evidence':{'code':e.code}}
            info=cache[str(file)];bound=info['bounds_mm']
            if bound is None:
                warnings.append({'code':'SYMBOL_ENVELOPE_UNAVAILABLE','page':number,'symbol':s['id']});continue
            angle=math.radians(s.get('rotation',0)/10);co,si=math.cos(angle),math.sin(angle)
            corners=[[xy[0]+co*x-si*y,xy[1]+si*x+co*y] for x,y in [(bound[0],bound[1]),(bound[0],bound[3]),(bound[2],bound[1]),(bound[2],bound[3])]]
            bbox=[min(p[0] for p in corners),min(p[1] for p in corners),max(p[0] for p in corners),max(p[1] for p in corners)]
            if not all(inside(p,area) for p in corners):issue('SYMBOL_ENVELOPE_OUTSIDE_DRAWING_AREA',number,symbol=s['id'],envelope_mm=bbox,area_mm=area)
            for old_id,old in placed:
                if min(old[2],bbox[2])-max(old[0],bbox[0])>1e-6 and min(old[3],bbox[3])-max(old[1],bbox[1])>1e-6:
                    issue('CONSERVATIVE_SYMBOL_ENVELOPES_OVERLAP',number,symbols=[old_id,s['id']],envelopes_mm=[old,bbox])
            placed.append((s['id'],bbox))
        for t in page.get('texts',[]):
            if not inside([t['x_mm'],t['y_mm']],area):issue('TEXT_ANCHOR_OUTSIDE_DRAWING_AREA',number,text=t['id'])
        for line in page.get('lines',[]):
            if any(not inside(point,area) for point in line['points_mm']):issue('GRAPHIC_OUTSIDE_DRAWING_AREA',number)
        evidence.append({'page':number,'drawing_area_mm':area,'area_source':'explicit plan envelope' if 'drawing_area_mm' in page else 'candidate default A3 landscape work envelope','native_paper_format_verified':False})
    locations={s['id']:p.get('id',p['number']) for p in plan['pages'] for s in p.get('symbols',[])}
    for connection in plan.get('connections',[]):
        reference=connection.get('via_reference')
        if reference:
            for side in ('from','to'):
                page=locations.get(connection[side].get('symbol_id'));area=areas.get(page)
                points=[reference[side+'_mm'],*reference.get(side+'_via_mm',[])]
                layout=reference.get(side+'_name_text')
                if layout and 'x_mm' in layout:points.append([layout['x_mm'],layout['y_mm']])
                if area and any(not inside(point,area) for point in points):issue('SIGNAL_ROUTE_OUTSIDE_DRAWING_AREA',page,connection=connection['id'],side=side)
        else:
            page=locations.get(connection['from'].get('symbol_id'));area=areas.get(page)
            if area and any(not inside(point,area) for point in connection.get('via_mm',[])):issue('WIRE_ROUTE_OUTSIDE_DRAWING_AREA',page,connection=connection['id'])
    report={'status':'FAIL' if issues else 'PARTIAL' if warnings else 'PASS','symbols_checked':checked,'issues':issues,'warnings':warnings,'pages':evidence,'scope':'Offline conservative symbol envelopes and text anchors only. This does not set native paper size or prove fonts, routing clearance or electrical connectivity.'}
    if issues:raise BridgeError('LAYOUT_CONFLICT','Plan violates the drawing envelope or has overlapping symbol envelopes.',details=report)
    return report
