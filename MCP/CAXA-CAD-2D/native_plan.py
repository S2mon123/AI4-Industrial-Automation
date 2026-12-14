"""Generate a bounded, non-executable primitive stream for offline CRX trials."""
import math

def stream(spec,s,index):
    if s.inserts or spec.layers or any(e.rotation or e.width_factor!=1 or e.alignment!='LEFT' or e.stroke_mm or e.font!='simhei.ttf' for e in s.entities):return None
    w,h=s.size()
    lines=[]
    def put(op,layer,*args):
        lines.append(' '.join(map(str,(op,layer,*args))))
    def chain(layer,pts):
        for a,b in zip(pts,pts[1:]):put('L',layer,*a,*b)
    def text(layer,p,height,t):
        put('T',layer,*p,height,t.encode('utf-16-be').hex())
    chain('FRAME',[(8,8),(w-8,8),(w-8,h-8),(8,h-8),(8,8)])
    chain('FRAME',[(8,24),(w-8,24)])
    text('FRAME',(13,14),3.2,spec.title)
    text('FRAME',(w-61,14),3.2,f'{s.paper}   1:1   {index}/{len(spec.sheets)}')
    for e in s.entities:
        a=e.layer
        if not a.isascii() or ' ' in a or len(a)>48:return None
        p=e.vertices()
        if e.type in ('line','rectangle','polyline'):
            chain(a,p+p[:int(e.closed or e.type=='rectangle')])
        elif e.type=='circle':put('C',a,*p[0],e.radius)
        elif e.type=='arc':put('A',a,*p[0],e.radius,*map(math.radians,e.angles))
        elif e.type=='text':text(a,p[0],e.height,e.text)
        elif e.type=='aligned':put('D',a,*p[0],*p[1],*e.bounds()[2])
        else:return None
    if len(lines)>25000:return None
    return 'EA1 '+str(len(lines))+'\n'+'\n'.join(lines)+'\n'
