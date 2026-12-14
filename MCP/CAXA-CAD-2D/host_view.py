"""Render host readback locally without loading external images or underlays."""
import io,math
from core import Pt,check
from jobs import job_dxf
from mcp.server.fastmcp import Image

def snapshot(job_id:str,lower:Pt|None=None,upper:Pt|None=None)->Image:
    """Render model-space readback to PNG. Supply two opposite mm corners for a detail view. Underlays, externally linked files and 3D data excluded."""
    from exporter import lock,plot
    import ezdxf
    from matplotlib.figure import Figure
    check((lower is None)==(upper is None),'both corners required')
    if lower is not None:
        check(all(math.isfinite(a) and math.isfinite(b) and b>a for a,b in zip(lower,upper)),'invalid window')
    with lock:
        d=ezdxf.readfile(job_dxf(job_id))
        check(len(d.entitydb)<100000,'preview too large')
        # Reject external image references and recursive insert definitions before rendering.
        for b in d.blocks:
            check(not (b.block.dxf.flags & 12),'external reference')
            for e in b:
                check(e.dxftype() not in ('IMAGE','PDFUNDERLAY','DWFUNDERLAY','DGNUNDERLAY','OLE2FRAME'),'external media not supported')
        budget=50000
        def count(block,depth):
            nonlocal budget
            check(depth<=12,'block nesting limit')
            for e in block:
                budget-=1
                check(budget>=0,'expanded entity limit')
                if e.dxftype()=='INSERT':
                    check(e.mcount==1,'multi-insert not supported')
                    count(d.blocks.get(e.dxf.name),depth+1)
        count(d.modelspace(),0)
        fig=Figure(figsize=(12,8))
        ax=fig.add_axes([.01,.01,.98,.98])
        plot(d,ax)
        if lower is not None:
            ax.set(xlim=(lower[0],upper[0]),ylim=(lower[1],upper[1]))
        ax.set_aspect('equal',adjustable='box')
        ax.axis('off')
        buf=io.BytesIO()
        fig.savefig(buf,format='png',dpi=130)
        fig.clear()
        return Image(data=buf.getvalue(),format='png')
