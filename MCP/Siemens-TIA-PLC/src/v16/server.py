"""V16 MCP: fixed native API actions in a disposable motor-demo workspace."""
from __future__ import annotations
import argparse,asyncio,json,subprocess,threading,queue,time,uuid
from contextlib import asynccontextmanager
from pathlib import Path
from mcp.server.fastmcp import FastMCP

class Native:
    def __init__(self,settings):
        self.settings=settings;self.process=None;self.lock=asyncio.Lock();self.responses=queue.Queue();self.error_file=None
    def start(self):
        workspace=Path(self.settings['workspace_root']);workspace.mkdir(parents=True,exist_ok=True)
        self.error_file=(workspace/'native-host.stderr.log').open('ab',buffering=0)
        self.process=subprocess.Popen([self.settings['native_host'],str(workspace)],
            cwd=str(Path(self.settings['api_dir']).parents[1]/'Bin'),
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.error_file,bufsize=0,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.responses=queue.Queue();process=self.process;responses=self.responses
        def read():
            try:
                for line in iter(process.stdout.readline,b''):responses.put(line)
            except (OSError,ValueError):pass
            finally:responses.put(None)
        threading.Thread(target=read,daemon=True).start()
    async def call(self,action,**parameters):
        async with self.lock:
            if self.process is None or self.process.poll() is not None:self.start()
            request_id=uuid.uuid4().hex
            self.process.stdin.write((json.dumps({'action':action,'request_id':request_id,**parameters},ensure_ascii=False)+'\n').encode('utf-8'))
            self.process.stdin.flush()
            timeout=float(self.settings.get('native_startup_timeout_seconds',900)) if action in ('create','open_owned','review_show','hmi_create','hmi_open') else 600
            deadline=time.monotonic()+timeout
            try:
                while time.monotonic()<deadline:
                    try:line=self.responses.get_nowait()
                    except queue.Empty:await asyncio.sleep(0.1);continue
                    if line is None:raise RuntimeError('Native host exited; inspect native-host.stderr.log')
                    response=json.loads(line)
                    if response.get('request_id')!=request_id:raise RuntimeError('Native protocol mismatch; rebuild native host')
                    return response
                raise RuntimeError('Native API timeout; inspect native-phase.log and project before retrying. No UI input was attempted')
            except BaseException:
                # A cancelled call can leave a late response in the pipe. Do not
                # reuse it for another write or automatically replay the write.
                if self.process.poll() is None:
                    self.process.kill();self.process.wait(timeout=5)
                raise
    async def close(self):
        if self.process:
            if self.process.poll() is None:
                self.process.stdin.close()
                try:self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=5)
            try:self.process.stdout.close()
            except OSError:pass
        if self.error_file:self.error_file.close()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path,required=True)
    args=parser.parse_args();settings=json.loads(args.config.read_text(encoding='utf-8'))
    native=Native(settings)
    from docs import Documentation
    documents=Documentation(settings.get('docs_index_directory'))
    @asynccontextmanager
    async def lifetime(app):
        try:yield {}
        finally:await native.close()
    app=FastMCP('Siemens V16 bounded LAD authoring',lifespan=lifetime,log_level='WARNING')
    @app.tool()
    async def siemens_v16_probe()->dict:
        """Read the actual V16 API identity and running portal list. No project writes."""
        return await native.call('probe')
    @app.tool()
    def siemens_v16_doc_search(query:str,kind:str='help',limit:int=8)->dict:
        """Search local V16 Help or API members with source IDs; never starts TIA."""
        return documents.search(query,kind,limit)
    @app.tool()
    def siemens_v16_doc_read(topic_id:str,offset:int=0,max_chars:int=12000)->dict:
        """Read a hash-checked V16 help topic, paginated; never starts TIA."""
        return documents.topic(topic_id,offset,max_chars)
    @app.tool()
    def siemens_v16_api_read(member:str)->dict:
        """Read an exact V16 API signature and XML comment from the local index."""
        return documents.api(member)
    @app.tool()
    def siemens_v16_session_status()->dict:
        """Inspect this MCP host and its last phases without attaching or authorizing TIA."""
        path=Path(settings['workspace_root'])/'native-phase.log'
        return {'native_host_pid':native.process.pid if native.process and native.process.poll() is None else None,
                'busy':native.lock.locked(),'phase_tail':path.read_text(encoding='utf-8').splitlines()[-10:] if path.exists() else [],
                'automatic_retry':False,'computer_use':False}
    @app.tool()
    async def siemens_v16_hmi(action:str,project_name:str='HMI_Motor_Test',xml_path:str='',kind:str='screen',device_type:str='OrderNumber:6AV2 124-0GC01-0AX0/16.0.0.0',artifact_directory:str='')->dict:
        """Classic V16 HMI isolated project: create/open/status/import/export/compile/save. No runtime or device download."""
        import re
        if action not in ('create','open','device','status','import','export','compile','save','metadata','show'):raise ValueError('Invalid action')
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,47}',project_name):raise ValueError('Invalid project name')
        if action in ('create','device','import','save') and not settings.get('allow_demo_authoring',False):raise RuntimeError('Demo authoring disabled')
        root=Path(settings['workspace_root']);folder=artifact_directory or str(root/'hmi-artifacts'/project_name)
        result=await native.call('hmi_'+action,name=project_name,project_path=str(root/project_name/(project_name+'.ap16')),
            xml=xml_path,kind=kind,device_type=device_type,artifact_directory=folder)
        if action=='compile' and result.get('ok'):
            return {**result,'native_api_ok':True,'ok':result['data']['compile']['errors']==0,'runtime_verified':False}
        return result
    @app.tool()
    async def siemens_v16_review_motor_lad_demo(project_name:str='Motor_SealIn_Reversing')->dict:
        """Open the saved demo, compile hardware/software, export for review and show OB1. No source import."""
        import re
        from datetime import datetime,timezone
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,47}',project_name):raise ValueError('Invalid project name')
        root=Path(settings['workspace_root']);folder=root/'reviews'/project_name/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
        result=await native.call('review_show',project_path=str(root/project_name/(project_name+'.ap16')),artifact_directory=str(folder))
        if not result.get('ok'):return result
        from motor_lad import verify_roundtrip
        expected=root/'artifacts'/project_name/'Main_motor_lad_fixed.xml'
        verified=verify_roundtrip(expected,Path(result['data']['main_export']))
        expected_tags={'Forward_Start':'%I0.0','Reverse_Start':'%I0.1','Stop_OK':'%I0.2','Overload_OK':'%I0.3','Forward_Run':'%Q0.0','Reverse_Run':'%Q0.1'}
        actual={t['name']:t['address'] for t in result['data']['tags']}
        tags_ok=actual==expected_tags and all(t['data_type'].casefold()=='bool' for t in result['data']['tags'])
        report={'ok':result['data']['compile']['errors']==0 and verified['verified'] and tags_ok,
            'review':result['data'],'roundtrip':verified,'tag_contract_matches':tags_ok,
            'configuration_warnings_present':result['data']['compile']['warnings']>0,
            'ok_means':'Review API completed and example graph/tag checks passed; inspect compile warnings and design scope separately',
            'design_scope':'Basic level-operated training example; restart prevention, contactor feedback and reversal delay are absent',
            'computer_use':False,'downloaded':False}
        (folder/'review_result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        return report
    @app.tool()
    async def siemens_v16_resume_motor_lad_demo(project_name:str='Motor_SealIn_Reversing')->dict:
        """Resume only a saved demo inside the configured workspace; import, compile and verify LAD."""
        import re
        if not settings.get('allow_demo_authoring',False):raise RuntimeError('Demo authoring disabled')
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,47}',project_name):raise ValueError('Invalid project name')
        root=Path(settings['workspace_root']);folder=root/'artifacts'/project_name
        opened=await native.call('open_owned',project_path=str(root/project_name/(project_name+'.ap16')),artifact_directory=str(folder))
        if not opened.get('ok'):return opened
        from motor_lad import generate_from_export,verify_roundtrip,validate_network_schemas
        target=folder/'Main_motor_lad_fixed.xml';generate_from_export(Path(opened['data']['main_export']),target)
        validate_network_schemas(target,Path(settings['api_dir'])/'Schemas')
        result=await native.call('import_compile_export',xml=str(target),show=True)
        if not result.get('ok'):return result
        if result['data']['compile']['errors'] or not result['data'].get('main_export'):
            return {'ok':False,'import':result['data'],'roundtrip':{'verified':False},'downloaded':False}
        verified=verify_roundtrip(target,Path(result['data']['main_export']))
        report={'ok':result['data']['compile']['errors']==0 and verified['verified'],
            'project':opened['data'],'import':result['data'],'roundtrip':verified,'computer_use':False,'downloaded':False}
        (folder/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        return report
    @app.tool()
    async def siemens_v16_create_motor_lad_demo(project_name:str='Motor_SealIn_Reversing')->dict:
        """Create a new offline motor demo via V16 Openness, import LAD, compile and re-export. Never download."""
        if not settings.get('allow_demo_authoring',False):raise RuntimeError('Demo authoring is not enabled in this profile')
        created=await native.call('create',name=project_name,cpu_type=settings['cpu_type'],with_ui=settings.get('with_ui',False))
        if not created.get('ok'):return created
        from motor_lad import generate_from_export,verify_roundtrip,validate_network_schemas
        baseline=Path(created['data']['main_export']);target=baseline.with_name('Main_motor_lad.xml')
        generate_from_export(baseline,target)
        validate_network_schemas(target,Path(settings['api_dir'])/'Schemas')
        imported=await native.call('import_compile_export',xml=str(target),show=settings.get('with_ui',False))
        if not imported.get('ok'):return {'ok':False,'create':created,'import':imported}
        if imported['data']['compile']['errors'] or not imported['data'].get('main_export'):
            return {'ok':False,'import':imported['data'],'roundtrip':{'verified':False},'downloaded':False}
        checked=verify_roundtrip(target,Path(imported['data']['main_export']))
        report={'ok':imported['data']['compile']['errors']==0 and checked['verified'],
          'create':created['data'],'import':imported['data'],'roundtrip':checked,
          'computer_use':False,'downloaded':False}
        (target.parent/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        return report
    app.run(transport='stdio')
if __name__=='__main__':main()
