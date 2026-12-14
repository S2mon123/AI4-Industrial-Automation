"""Portable MCP launcher and client config generator for Windows."""
import sys,os,json,subprocess,asyncio
from pathlib import Path
MODULE=Path(__file__).resolve().parent
HOME_DIR=MODULE.parent if (MODULE.parent/'runtime/python312.zip').is_file() else MODULE
WORK=HOME_DIR/'workspace'
def command(write):
    return {'command':sys.executable,'args':['-u',str(MODULE/'server.py')],'cwd':str(MODULE),
            'env':{'CAXA_MCP_MODE':'sandbox_write' if write else 'read','CAXA_MCP_WORKSPACE':str(WORK)}}
async def check_service():
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    async with stdio_client(StdioServerParameters(**command(False))) as io:
        async with ClientSession(*io) as client:
            reply=await client.initialize()
            tools=await client.list_tools()
            names={tool.name for tool in tools.tools}
            health=await client.call_tool('caxa_health',{})
            if health.isError or not {'caxa_host_execute','caxa_host_plan','caxa_insert_blocks'}<=names:
                raise RuntimeError('MCP handshake failed')
            info=json.loads(health.content[0].text)
            if info['write'] or not info['workspace'] or reply.serverInfo.version!=info['version']:
                raise RuntimeError('configuration mismatch')
            return dict(tool_count=len(names),health=info)
if __name__=='__main__':
    WORK.mkdir(exist_ok=True)
    for mode in ('read','write'):
        cfg=command(mode=='write')
        body={'mcpServers':{'caxa-cad-2d':cfg}}
        (HOME_DIR/f'mcp-{mode}.json').write_text(json.dumps(body,ensure_ascii=False,indent=2),encoding='utf8')
        q=json.dumps
        toml=f"""[mcp_servers.caxa-cad-2d]
command = {q(cfg['command'],ensure_ascii=False)}
args = {q(cfg['args'],ensure_ascii=False)}
cwd = {q(cfg['cwd'],ensure_ascii=False)}
startup_timeout_sec = 60
tool_timeout_sec = 300

[mcp_servers.caxa-cad-2d.env]
CAXA_MCP_MODE = "{cfg['env']['CAXA_MCP_MODE']}"
CAXA_MCP_WORKSPACE = {q(str(WORK),ensure_ascii=False)}
"""
        (HOME_DIR/f'codex-{mode}.toml').write_text(toml,encoding='utf8')
    result=asyncio.run(asyncio.wait_for(check_service(),60))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    (HOME_DIR/'local-status.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print('OK. Generated read and write client configurations in',HOME_DIR)
