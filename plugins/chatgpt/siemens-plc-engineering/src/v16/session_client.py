"""Hold one MCP session for bounded file-queue requests during iterative engineering."""
import argparse,asyncio,json,sys
from pathlib import Path
from datetime import timedelta
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from run_mcp import unpack

async def main(a):
    a.queue.mkdir(parents=True,exist_ok=True)
    params=StdioServerParameters(command=sys.executable,args=['-u',str(Path(__file__).with_name('server.py')),'--config',str(a.config.resolve())])
    async with stdio_client(params) as io:
        async with ClientSession(*io) as session:
            await session.initialize()
            print('MCP_SESSION_READY',flush=True)
            while not (a.queue/'STOP').exists():
                for p in sorted(a.queue.glob('*.request.json')):
                    reply=p.with_name(p.name.replace('.request.json','.reply.json'))
                    if reply.exists():continue
                    req=json.loads(p.read_text(encoding='utf-8'))
                    if req['tool'] not in ('siemens_v16_hmi','siemens_v16_probe','siemens_v16_session_status'):
                        value={'ok':False,'error':'Tool outside fixed HMI session scope'}
                    else:
                        try:value=unpack(await session.call_tool(req['tool'],req.get('arguments',{}),read_timeout_seconds=timedelta(seconds=3900)))
                        except Exception as e:value={'ok':False,'error':repr(e)}
                    reply.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
                    print(json.dumps({'reply':str(reply),'ok':value.get('ok')},ensure_ascii=False),flush=True)
                await asyncio.sleep(1)

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',type=Path,required=True);p.add_argument('--queue',type=Path,required=True)
    asyncio.run(main(p.parse_args()))
