import math
from core import DrawingSpec,check,PAPER
from engineering import review

def plate(width:float=160,height:float=90,diameter:float=10,edge:float=15,columns:int=3,rows:int=2,paper:str='A3')->dict:
    """Build a rectangular plate with a regular through-hole pattern. Returns net area, perimeter and minimum ligament. mm, no process allowance."""
    check(2<=columns<=30 and 2<=rows<=30 and 0<diameter<2*edge,'hole count or edge clearance')
    dx,dy=(width-2*edge)/(columns-1),(height-2*edge)/(rows-1)
    check(min(dx,dy)>diameter,'overlapping holes')
    check(paper in PAPER,'paper')
    w,h=PAPER[paper]
    x,y=(w-width)/2+8,(h-height)/2+10
    es=[dict(type='rectangle',points=[[x,y],[x+width,y+height]],id='plate')]
    for i in range(columns):
        for j in range(rows):
            es.append(dict(type='circle',points=[[x+edge+i*dx,y+edge+j*dy]],radius=diameter/2,id=f'H{i}_{j}'))
    for i in range(columns):
        u=x+edge+i*dx
        es.append(dict(type='line',layer='CENTER',id=f'CX{i}',points=[[u,y-3],[u,y+height+3]]))
    for j in range(rows):
        v=y+edge+j*dy
        es.append(dict(type='line',layer='CENTER',id=f'CY{j}',points=[[x-3,v],[x+width+3,v]]))
    if min(dx,dy,edge)>=12:
        for i,(p,q,off) in enumerate([
                ((x,y+height),(x+edge,y+height),12),
                ((x+edge,y+height),(x+edge+dx,y+height),12),
                ((x+width,y),(x+width,y+edge),-14),
                ((x+width,y+edge),(x+width,y+edge+dy),-14)]):
            es.append(dict(type='aligned',layer='DIM',id=f'pitch{i}',points=[p,q],offset=off))
    for k,end,off in [('width',[x+width,y],-16),('height',[x,y+height],18)]:
        es.append(dict(type='aligned',id=k,points=[[x,y],end],offset=off,layer='DIM'))
    es.append(dict(type='text',id='legend',text=f'{columns*rows} x DIA {diameter:g}   PITCH {dx:.3f} x {dy:.3f}   EDGE {edge:g}',points=[[x,y+height+24]],height=3,layer='NOTE'))
    spec=DrawingSpec(title='孔板 / 布孔复核',sheets=[dict(id='S1',paper=paper,entities=es)])
    n=columns*rows
    return dict(spec=spec.model_dump(exclude_defaults=True),plan=review(spec),net_area_mm2=width*height-n*math.pi*(diameter/2)**2,
                cut_mm=2*(width+height)+n*math.pi*diameter,min_ligament_mm=min(edge-diameter/2,dx-diameter,dy-diameter))

def preview(spec:DrawingSpec,page:int=1):
    """Render one paper sheet to an in-memory PNG for visual review."""
    import io
    from mcp.server.fastmcp import Image
    from matplotlib.figure import Figure
    from exporter import draw,plot,lock
    check(1<=page<=len(spec.sheets),'page number')
    review(spec)
    s=spec.sheets[page-1]
    w,h=s.size()
    with lock:
        d,_=draw(spec,s,page,None)
        fig=Figure(figsize=(12*w/max(w,h),12*h/max(w,h)))
        ax=fig.add_axes([0,0,1,1])
        plot(d,ax)
        ax.set(xlim=(0,w),ylim=(0,h),aspect='equal')
        ax.axis('off')
        buf=io.BytesIO()
        fig.savefig(buf,format='png',dpi=120)
        fig.clear()
        return Image(data=buf.getvalue(),format='png')
