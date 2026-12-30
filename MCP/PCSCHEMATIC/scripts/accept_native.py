"""Portable acceptance of the prepared two-terminal example through the actual MCP entry."""
import argparse,asyncio,hashlib,json,os,sys,uuid
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from pcsbridge.config import Config
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--plan',required=True,help='workspace-relative plan produced by prepare_native_example.py');p.add_argument('--evidence',required=True)
ns=p.parse_args();cfg=Config.load(ns.config)
async def main():
    result={};job='accept-'+uuid.uuid4().hex[:8]
    params=StdioServerParameters(command=sys.executable,args=[str(root/'start_mcp.py'),'--config',str(Path(ns.config).resolve())],cwd=str(cfg.workspace),env={**os.environ,'PYTHONIOENCODING':'utf-8'})
    async with stdio_client(params) as (rx,tx):
        async with ClientSession(rx,tx) as c:
            await c.initialize()
            async def call(op,**a):
                response=await c.call_tool('pcschematic_'+op,{'arguments':a});result[op]=response.structuredContent
                if response.isError:raise RuntimeError(response.structuredContent)
                return response.structuredContent['result']
            await call('health');await call('connect')
            v=await call('validate_plan',filename=ns.plan)
            h=hashlib.sha256(cfg.path(ns.plan).read_bytes()).hexdigest()
            build=await call('build',filename=ns.plan,sha256=h,source_hashes=v['source_hashes'],job_id=job)
            assert build['state']=='PASS' and build['result']['reopened'],build
            f=f'outputs/{job}/project.pro';h=build['result']['sha256']
            lists=await call('export_lists',filename=f,sha256=h,job_id=job+'-lists')
            assert lists['state']=='PASS' and lists['result']['status']=='PASS',lists
            raw=json.loads(Path(lists['result']['files'][0]).read_text('utf8'))
            assert any({d['symbol']['name'] for d in row if d['symbol']}=={'-X1','-X2'} for row in raw['lists']['terminals']['rows'])
            pdf=await call('export_pdf',filename=f,sha256=h,job_id=job+'-pdf')
            assert pdf['state']=='PASS',pdf
            await call('disconnect')
    result.update(assertions='PASS',job_id=job)
    output=Path(ns.evidence).resolve();output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print('PASS: native MCP acceptance. Evidence: '+str(output))
asyncio.run(main())
