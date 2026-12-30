import asyncio,sys,tempfile,hashlib
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from redraw import redraw
async def verify():
    with tempfile.TemporaryDirectory(prefix='工程 目录 ') as folder:
        f=Path(folder)/'样例.PRO'
        f.write_text(".PCsCADProject sample V20.0\n.PageNo 1\n.Title demo\n.polyline 0 0 0 0 1 0 0 250\n.Point 0 0 0\n.Point 0 5000 0\n.end\n",encoding='utf8')
        h=hashlib.sha256(f.read_bytes()).hexdigest()
        cfg=StdioServerParameters(command=sys.executable,args=['-u',str(Path(__file__).resolve().with_name('start_mcp.py'))],cwd=folder,env={'PCSCHEMATIC_MCP_WORKSPACE':folder})
        async with stdio_client(cfg) as (rx,tx):
            async with ClientSession(rx,tx) as c:
                await c.initialize()
                assert len((await c.list_tools()).tools)==4
                req=dict(filename=f.name,sha256=h,page=1)
                for n,a in [('health',{}),('project',dict(filename=f.name)),('page',req),('records',dict(req,kind='.Point'))]:
                    r=await c.call_tool('pcschematic_'+n,a)
                    assert not r.isError,r.content
                    if n=='page':assert r.structuredContent['items'][0]['end']==[5,0]
                assert (await c.call_tool('pcschematic_page',dict(req,sha256='old'))).isError
                assert (await c.call_tool('pcschematic_project',dict(filename='../x.PRO'))).isError
        redraw(f,Path(folder)/'out')
        assert hashlib.sha256(f.read_bytes()).hexdigest()==h
        print('PASS')
if __name__=='__main__':asyncio.run(verify())
