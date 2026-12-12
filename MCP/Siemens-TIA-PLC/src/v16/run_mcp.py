"""Keep one MCP client session alive through vendor authorization and demo authoring."""
import argparse,asyncio,json,sys
from datetime import timedelta
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

def unpack(result):
    return result.structuredContent or json.loads(next(c.text for c in result.content if c.type=='text'))

async def run(args):
    params=StdioServerParameters(command=sys.executable,args=['-u',str(Path(__file__).with_name('server.py')),'--config',str(args.config.resolve())])
    args.result.parent.mkdir(parents=True,exist_ok=True)
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            pending=asyncio.create_task(session.call_tool('siemens_v16_'+args.action+'_motor_lad_demo',
                {'project_name':args.project},read_timeout_seconds=timedelta(seconds=3900)))
            last=None
            while not pending.done():
                await asyncio.wait([pending],timeout=30)
                if pending.done():break
                status=unpack(await session.call_tool('siemens_v16_session_status'))
                value=json.dumps(status,ensure_ascii=False,sort_keys=True)
                if value!=last:
                    args.result.with_suffix('.state.json').write_text(value,encoding='utf-8')
                    print(value,flush=True);last=value
            result=unpack(await pending)
            args.result.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps({'result_file':str(args.result),'ok':result.get('ok')},ensure_ascii=False),flush=True)
            if args.hold_for_review and result.get('ok'):
                pid=result.get('review',{}).get('portal_pid')
                if not pid:raise RuntimeError('No review Portal PID; cannot claim a visible review session')
                print(json.dumps({'review_session_held':True,'portal_pid':pid,'ends_when':'User closes this Portal or client is stopped'}),flush=True)
                while True:
                    await asyncio.sleep(30)
                    state=unpack(await session.call_tool('siemens_v16_probe'))
                    if not state.get('ok') or not any(p['id']==pid for p in state['data']['processes']):break
            return 0 if result.get('ok') else 1

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',type=Path,required=True);p.add_argument('--result',type=Path,required=True)
    p.add_argument('--action',choices=['create','resume','review'],default='resume');p.add_argument('--project',required=True)
    p.add_argument('--hold-for-review',action='store_true',help='Keep the MCP client alive until the shown Portal is closed')
    raise SystemExit(asyncio.run(run(p.parse_args())))
