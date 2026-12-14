import os,json,math,ctypes
from pathlib import Path
from collections import Counter
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import Settings
Settings.model_rebuild()
from core import DrawingSpec,Pt,check,Entity
from engineering import Edit,diff,review,edit
from exchange import workspace,inspect_dxf,convert

app=FastMCP('CAXA CAD 2D')
from tools_extra import plate,preview
from checks import stack,contour,dxf_diff
app.tool(name='caxa_tolerance_stack')(stack)
app.tool(name='caxa_contour')(contour)
app.tool(name='caxa_compare_dxf')(dxf_diff)
app.tool(name='caxa_plate')(plate)
app.tool(name='caxa_preview')(preview)
from wiring import trace
from shop import schedule,annotate
from rebuild import rebuild
for fn in (trace,schedule,annotate,rebuild):
    app.tool(name='caxa_'+fn.__name__)(fn)
from core import Definition,Placement
import symbols
@app.tool()
def caxa_insert_blocks(spec:DrawingSpec,sheet:str,placements:list[Placement],definitions:list[Definition]|None=None)->dict:
    """Define reusable local geometry and place named blocks with editable attributes. Local origin (0,0), mm."""
    return symbols.place(spec,sheet,placements,definitions or [])

from drafting import corner,pattern
app.tool(name='caxa_corner')(corner)
app.tool(name='caxa_polar_array')(pattern)
from host_view import snapshot
app.tool(name="caxa_host_snapshot")(snapshot)
import assembly
app.tool(name='caxa_assembly_plan')(assembly.plan)
app.tool(name='caxa_assembly_export')(assembly.export)
import jobs
for fn in (jobs.fingerprint,jobs.plan,jobs.execute,jobs.result,jobs.inventory):
    app.tool(name='caxa_host_'+fn.__name__)(fn)
base=Path(__file__).resolve().parent

@app.tool()
def caxa_health()->dict:
    """Return actual operating mode. No host launch."""
    try:root=str(workspace())
    except (ValueError,OSError):root=None
    return dict(capabilities={'offline':True,'desktop_operations':['EXB_READBACK','DXF_IMPORT','NEW_EXB','EDIT_COPY'],'user_session':False,'approval_required':True,'job_timeout_sec':160},version='0.5.1',workspace=root,write=bool(root and os.name=='nt' and os.getenv('CAXA_MCP_MODE')=='sandbox_write'),native=jobs.discover(),route='ISOLATED_DESKTOP',active_document=False,crx=False,approval='Windows local dialog')

@app.tool()
def caxa_example(name:str='shaft')->dict:
    """Load supplied shaft, assembly, electrical plate or panel fixture."""
    check(name in ('shaft','assembly','electrical','plate','panel'),'unknown example')
    return json.loads((base/'examples'/f'{name}.json').read_text('utf-8-sig'))

@app.tool()
def caxa_plan(spec:DrawingSpec)->dict:
    """Validate and screen sheets. Returns immutable drawing digest for export."""
    return review(spec)

@app.tool()
def caxa_query(spec:DrawingSpec,sheet:str='',layer:str='',kind:str='',contains:str='',start:int=0,limit:int=100)->dict:
    """Filter entities and measure length and area in mm and mm²."""
    check(start>=0 and 0<limit<=200,'pagination')
    rows=[(s.id,e) for s in spec.sheets for e in s.entities if (not sheet or sheet==s.id) and (not layer or layer==e.layer) and (not kind or kind==e.type) and contains in (e.text or '')]
    return dict(matched=len(rows),items=[dict(sheet=s,entity=e.model_dump(exclude_defaults=True),**e.measure()) for s,e in rows[start:start+limit]])

@app.tool()
def caxa_edit(spec:DrawingSpec,operations:list[Edit])->dict:
    """Atomic in-memory edits. name = target sheet for add, prefix for array/copy, layer or replacement text. value = degrees, scale or radius. mirror_x reflects across horizontal through origin."""
    new=edit(spec,operations)
    return dict(spec=new.model_dump(exclude_defaults=True),changes=diff(spec,new),plan=review(new))

@app.tool()
def caxa_compare(before:DrawingSpec,after:DrawingSpec)->dict:
    """Compare by entity IDs, sheet order, BOM and net data."""
    return diff(before,after)

@app.tool()
def caxa_inspect_dxf(filename:str,layer:str='',kind:str='',start:int=0,limit:int=100)->dict:
    """Inspect a trusted local text DXF basename including INSERT attributes without saving."""
    return inspect_dxf(filename,layer,kind,start,limit)

@app.tool()
def caxa_extract_dxf(filename:str,sha256:str,paper:str='A3',delta:Pt=(0,0),handles:list[str]|None=None)->dict:
    """Extract selected mm XY primitives as a new spec. Omits source styles, layouts and metadata. Empty selection means all model entities."""
    new=convert(filename,sha256,paper,delta,handles or [])
    return dict(spec=new.model_dump(exclude_defaults=True),plan=review(new))

@app.tool()
def caxa_export(spec:DrawingSpec,digest:str)->dict:
    """Approve on desktop and export a new DXF/PDF bundle. Never writes an existing document."""
    check(caxa_health()['write'],'read only or workspace unavailable')
    root=workspace()
    plan=review(spec)
    check(plan['wiring']['status']!='FAIL','wiring errors')
    check(digest==plan['digest'],'stale plan')
    msg=f"新建 DXF、PDF 和审计包，含 {len(spec.sheets)} 页。检查提示 {len(plan['issues'])} 条。仅供复核。\n{root}\nSHA256 {digest}\n确认写入？"
    check(ctypes.windll.user32.MessageBoxW(None,msg,'CAXA MCP',0x124)==6,'declined')
    check(root==workspace(),'workspace changed')
    from exporter import export
    return export(spec,root)

app._mcp_server.version = '0.5.1'

if __name__=='__main__':
    # Load native math libraries before Windows starts blocking reads on stdin.
    import numpy,shapely,ezdxf
    import logging
    logging.getLogger('ezdxf').setLevel(logging.WARNING)
    app.run(transport='stdio')
