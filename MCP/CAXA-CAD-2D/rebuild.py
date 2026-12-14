"""Conservative 2D extraction. Discard ambiguous geometry instead of silently fitting it."""
import io,re,stat,math,hashlib
from pathlib import Path
import numpy as np
from core import DrawingSpec,check,Pt,PAPER
from exchange import workspace

def raster(raw,threshold,minimum):
    from PIL import Image
    im=Image.open(io.BytesIO(raw))
    w,h=im.size
    check(w*h<=12000000 and min(w,h)>=16,'image size')
    im=im.convert('RGBA')
    bg=Image.new('RGB',im.size,'white')
    bg.paste(im,mask=im.getchannel('A'))
    gray=np.asarray(bg.convert('L'))
    mask=gray<threshold
    check(0<mask.mean()<0.25,'empty or dense image')
    lines=[]
    for axis,arr in enumerate((mask,mask.T)):
        active={}
        for y,row in enumerate(arr):
            runs=np.flatnonzero(np.diff(np.r_[False,row,False])).reshape(-1,2)
            now={}
            for x,u in runs:
                if u-x<minimum:continue
                prev=active.get((x,u))
                if prev is None:
                    prev=[int(x),int(u-1),y,y,axis]
                    lines.append(prev)
                    check(len(lines)<=1800,'noisy image')
                prev[3]=y
                now[x,u]=prev
            active=now
    out=[]
    for x,u,y,v,axis in lines:
        if v-y>10:continue
        c=(v+y)/2
        out.append(((c,h-1-x),(c,h-1-u)) if axis else ((x,h-1-c),(u,h-1-c)))
    return out,dict(source_pixels=[w,h],limitations='Horizontal/vertical runs only. Inspect crossings, stroke width and gaps. No OCR.')

def vector(raw,page):
    from pypdf import PdfReader
    from pypdf.generic import ContentStream
    reader=PdfReader(io.BytesIO(raw))
    check(not reader.is_encrypted and 1<=page<=len(reader.pages)<=50,'encrypted PDF or page range')
    pg=reader.pages[page-1]
    check(pg.rotation==0,'rotate PDF to zero before extraction')
    unit=float(pg.user_unit)*25.4/72
    origin=np.array([float(pg.cropbox.left),float(pg.cropbox.bottom)])
    matrix=np.eye(3)
    stack=[]
    out=[]
    path=[]
    current=first=None
    ignored=set()
    def xy(x,y):return tuple(((matrix@np.array([float(x),float(y),1]))[:2]-origin)*unit)
    def line(p):
        nonlocal current
        if current is not None and current!=p:path.append((current,p))
        current=p
    ops=ContentStream(pg.get_contents(),reader).operations
    check(len(ops)<=150000,'PDF operation budget')
    for args,op in ops:
        if op==b'q':stack.append(matrix)
        elif op==b'Q':matrix=stack.pop()
        elif op==b'cm':
            a,b,c,d,e,f=map(float,args)
            matrix=matrix@np.array([[a,c,e],[b,d,f],[0,0,1]])
        elif op==b'm':first=current=xy(*args)
        elif op==b'l':line(xy(*args))
        elif op==b're':
            x,y,w,h=map(float,args)
            first=current=xy(x,y)
            for p in [(x+w,y),(x+w,y+h),(x,y+h),(x,y)]:line(xy(*p))
        elif op in (b'c',b'v',b'y'):
            ignored.add('curves')
            current=xy(*args[-2:])
        elif op==b'h' and first is not None:line(first)
        elif op in (b'n',b'S',b's',b'B',b'B*',b'b',b'b*',b'f',b'F',b'f*'):
            if op in (b's',b'b',b'b*') and first is not None:line(first)
            if op in (b'S',b's',b'B',b'B*',b'b',b'b*'):out.extend(path)
            elif path:ignored.add('non-stroked paths')
            path=[]
            first=current=None
        elif op in (b'Do',b'BT',b'W',b'W*',b'INLINE IMAGE'):ignored.add(op.decode())
    return out,dict(page=page,omissions=sorted(ignored),limitations='Stroked straight segments in page stream only. No forms, clipping, text, images or curves.')

def rebuild(filename:str,scale:float,paper:str='A3',origin:Pt=(25,40),page:int=1,threshold:int=128,minimum:int=20)->dict:
    """Extract editable lines from trusted PDF or PNG/JPEG. Explicit scale is model mm per pixel for images or model mm per PDF mm. Align minimum bounds to origin."""
    check(0<scale<=10000 and 1<=threshold<=254 and 5<=minimum<=5000,'calibration required')
    check(re.fullmatch(r'[\w .()-]{1,100}\.(pdf|png|jpe?g)',filename,re.I) and not Path(filename).is_reserved(),'basename only')
    f=workspace()/filename
    st=f.lstat()
    check(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and not getattr(st,'st_file_attributes',0)&1024 and st.st_size<=8000000,'invalid file')
    raw=f.read_bytes()
    if f.suffix.lower()=='.pdf':lines,notes=vector(raw,page)
    else:
        check(page==1,'image page')
        lines,notes=raster(raw,threshold,minimum)
    check(0<len(lines)<=2000,'no supported lines or too many segments')
    x,y=np.min(np.array(lines).reshape(-1,2),axis=0)
    entities=[dict(id=f'R{i}',type='line',layer='REVIEW',points=[[round(origin[0]+(u-x)*scale,6),round(origin[1]+(v-y)*scale,6)] for u,v in pair]) for i,pair in enumerate(lines)]
    spec=DrawingSpec(title='重建草稿 / 需核对比例和缺项',sheets=[dict(id='R',paper=paper,entities=entities)])
    return dict(spec=spec.model_dump(exclude_defaults=True),sha256=hashlib.sha256(raw).hexdigest(),scale=scale,review_required=True,**notes)
