import asyncio,json,os,sys
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

def test_actual_stdio_missing_workspace(tmp_path):
    root=Path(__file__).resolve().parents[1]
    async def run():
        params=StdioServerParameters(command=sys.executable,args=[str(root/'start_mcp.py')],cwd=str(tmp_path),
                                    env={**os.environ,'PCSCHEMATIC_MCP_WORKSPACE':'','PYTHONIOENCODING':'utf-8'})
        async with stdio_client(params) as (r,w):
            async with ClientSession(r,w) as client:
                await client.initialize()
                tools=(await client.list_tools()).tools
                contracts=json.loads((root/'docs/TOOLS.json').read_text('utf8'))
                assert {t.name for t in tools}=={'pcschematic_'+name for name in contracts['operations']}
                health=await client.call_tool('pcschematic_health',{})
                assert not health.isError
                content=health.structuredContent
                assert content['ok'] and content['result']['transport_ready']
                refused=await client.call_tool('pcschematic_build',{'arguments':{}})
                assert not refused.structuredContent['ok']
    asyncio.run(run())
