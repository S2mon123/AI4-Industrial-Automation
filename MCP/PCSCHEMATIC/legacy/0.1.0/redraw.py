"""Local explicit CLI. Rebuild entities on empty modelspaces; no import, XREF or raster background."""
import json,sys,hashlib
from pathlib import Path
import ezdxf
from project import parse,summary,strokes,draw
def redraw(source,target):
    if source.stat().st_size>24000000:raise ValueError('size')
    d=parse(source.read_bytes())
    target.mkdir(exist_ok=False)
    info=summary(d)
    for n,page in enumerate(info['pages'],1):
        result=strokes(d,n)
        doc=draw(result)
        f=target/f'page-{n:02}.dxf'
        doc.saveas(f)
        reopened=ezdxf.readfile(f)
        audit=reopened.audit()
        if audit.errors or audit.fixes or len(reopened.modelspace())!=len(result['entities']):raise ValueError(f.name)
        for r in result['entities']:
            e=reopened.entitydb[r['handle']]
            if e.dxf.layer!=r['dxf_layer'] or e.dxftype()!=r['kind'].upper():raise ValueError(r['handle'])
            if r['kind']=='line' and any(abs(a-b)>1e-7 for k in ('start','end') for a,b in zip(e.dxf.get(k),r[k])):raise ValueError('coordinate drift')
        page.update(entities=len(result['entities']),issues=result['issues'],sha256=hashlib.sha256(f.read_bytes()).hexdigest())
        f.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
    (target/'index.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf8')
    print(len(info['pages']),sum(p['entities'] for p in info['pages']))
if __name__=='__main__':redraw(Path(sys.argv[1]),Path(sys.argv[2]))

