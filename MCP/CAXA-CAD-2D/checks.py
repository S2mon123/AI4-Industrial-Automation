from core import DrawingSpec,Strict,ID,Field,Literal,check,unique
import math
from decimal import Decimal

class Link(Strict):
    id:ID
    nominal:Decimal=Field(ge=0,le=1000000,max_digits=14,decimal_places=7)
    lower:Decimal=Field(ge=-10000,le=10000,max_digits=14,decimal_places=7)
    upper:Decimal=Field(ge=-10000,le=10000,max_digits=14,decimal_places=7)
    sign:Literal[1,-1]=1

def stack(links:list[Link],required_min:float|None=None,required_max:float|None=None)->dict:
    """Worst-case linear tolerance chain in mm. Supply signed deviations and coefficient sign. For clearance use bore +1, shaft -1."""
    check(1<=len(links)<=200,'chain length')
    unique(x.id for x in links)
    lo=hi=nom=Decimal(0)
    for x in links:
        check(x.lower<=x.upper and x.nominal+x.lower>=0,'bad limits '+x.id)
        a,b=sorted([(x.nominal+d)*x.sign for d in (x.lower,x.upper)])
        lo+=a
        hi+=b
        nom+=x.nominal*x.sign
    if None not in (required_min,required_max):check(required_min<=required_max,'invalid limits')
    match=None if required_min is None and required_max is None else (required_min is None or lo>=Decimal(str(required_min))) and (required_max is None or hi<=Decimal(str(required_max)))
    return dict(nominal=float(nom),minimum=float(lo),maximum=float(hi),spread=float(hi-lo),within_limits=match)

def contour(spec:DrawingSpec,sheet:str,outer:str,holes:list[str],thickness_mm:float|None=None,density_kg_m3:float|None=None)->dict:
    """Screen one plate. Explicit closed contours, no inferred holes. Circles use exact area and length, polygonal approximation for clearance."""
    import shapely as sh
    check(len(holes)<=500,'too many holes')
    unique([outer,*holes])
    items={e.id:e for s in spec.sheets if s.id==sheet for e in s.entities}
    def shape(k):
        check(k in items,'missing '+k)
        e=items[k]
        if e.type=='circle':return sh.Point(e.points[0]).buffer(e.radius,quad_segs=128)
        check(e.type=='rectangle' or e.closed,'closed contour required')
        p=sh.Polygon(e.vertices())
        check(p.is_valid,'invalid '+k)
        return p
    boundary=shape(outer)
    shapes=[shape(k) for k in holes]
    minimum=None
    if shapes:
        check(all(sh.contains_properly(boundary,p) for p in shapes),'hole touches or exceeds outer contour')
        minimum=min(p.distance(boundary.exterior) for p in shapes)
        if len(shapes)>1:
            tree=sh.STRtree(shapes)
            for i,p in enumerate(shapes):
                check(len(tree.query(p,predicate='intersects'))==1,'touching or overlapping holes '+holes[i])
                _,distances=tree.query_nearest(p,exclusive=True,return_distance=True)
                minimum=min(minimum,float(min(distances)))
    area=items[outer].measure()['area']-sum(items[k].measure()['area'] for k in holes)
    length=sum(items[k].measure()['length'] for k in [outer,*holes])
    mass=None
    if thickness_mm is not None or density_kg_m3 is not None:
        check(thickness_mm is not None and density_kg_m3 is not None and 0<thickness_mm<=10000 and 0<density_kg_m3<=100000,'supply thickness and density')
        mass=area*thickness_mm*density_kg_m3*1e-9
    return dict(area_mm2=area,boundary_length_mm=length,estimated_mass_kg=mass,approx_clearance_mm=minimum,
                scope='Selected contours only. Assumes constant thickness and through cuts. Circle chord error per edge <= radius * 0.000019.')

def dxf_diff(first:str,second:str)->dict:
    """Compare model-space DXF objects by handle. Attribute edits are included. No block definitions, paper space or styles."""
    from exchange import load
    from ezdxf.lldxf.tagwriter import TagCollector
    import hashlib
    def index(filename):
        d,h=load(filename)
        rows={}
        for e in d.modelspace():
            tags=TagCollector.dxftags(e,dxfversion=d.dxfversion)
            rows[e.dxf.handle]=hashlib.sha256(repr(tags).encode()).hexdigest()
        return rows,h,d.units
    a,x,u=index(first)
    b,y,v=index(second)
    groups=dict(removed=sorted(a.keys()-b.keys()),added=sorted(b.keys()-a.keys()),changed=sorted(k for k in a.keys()&b.keys() if a[k]!=b[k]))
    return dict(hashes=[x,y],units=[u,v],counts={k:len(g) for k,g in groups.items()},handles={k:g[:500] for k,g in groups.items()},scope='Requires common handle lineage. Tag differences include metadata.')
