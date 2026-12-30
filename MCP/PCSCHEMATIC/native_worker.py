"""Private line-delimited JSON worker. COM objects remain in this one STA thread."""
import json
import sys
import traceback
from pathlib import Path
from pcsbridge.config import Config
from pcsbridge.errors import BridgeError

def main():
    import pythoncom
    from pcsbridge.native import Adapter
    from pcsbridge.runtime_identity import RuntimeIdentity
    identity=RuntimeIdentity()
    pythoncom.CoInitialize()
    adapter=None
    try:
        for line in sys.stdin:
            request={}
            try:
                request=json.loads(line)
                loaded=identity.check()
                if request.get('source_identity')!=loaded:raise BridgeError('RUNTIME_SOURCE_CHANGED','MCP and native worker source fingerprints differ; native command refused.')
                d=request['config']
                cfg=Config(Path(d['workspace']),Path(d['runtime']),tuple(Path(p) for p in d['installation_roots']),
                           Path(d['executable']) if d['executable'] else None,d['expected_major'],d['allow_write'],d['timeout'],d['native_launch'])
                from pcsbridge.environment import isolate_worker_temp
                worker_environment=isolate_worker_temp(cfg.runtime)
                if adapter is None:adapter=Adapter(cfg)
                action=request['action'];args=request.get('arguments',{})
                if action=='connect':result=adapter.connect()
                elif action=='disconnect':result=adapter.disconnect()
                elif action=='inspect':result=adapter.inspect(Path(args['path']),args.get('detail',False))
                elif action=='build':result=adapter.build(args['plan'],Path(args['target']))
                elif action=='mechanical_layout':
                    from pcsbridge.capability_native import mechanical
                    result=mechanical(adapter,args['plan'],Path(args['target']),args.get('files',{}))
                elif action=='regenerate_reports':
                    from pcsbridge.report_refresh import refresh
                    result=refresh(adapter,Path(args['source']),args['reports'],args['files'],Path(args['target']))
                elif action=='pneumatic_diagram':
                    from pcsbridge.capability_native import pneumatic
                    result=pneumatic(adapter,args['plan'],args['files'],Path(args['target']))
                elif action=='lists':result=adapter.lists(Path(args['path']))
                elif action=='library':result=adapter.read_library(Path(args['path']))
                elif action=='edit':result=adapter.edit(Path(args['source']),args['edits'],Path(args['target']),args.get('intent'))
                elif action=='edit_page_texts':
                    from pcsbridge.page_text_edit import move_copy
                    result=move_copy(adapter,Path(args['source']),args['edits'],Path(args['target']))
                elif action=='pdf':result=adapter.pdf(Path(args['source']),Path(args['folder']))
                elif action=='clone':result=adapter.clone(Path(args['source']),Path(args['target']))
                elif action=='list_file':result=adapter.list_file(Path(args['source']),Path(args['format']),Path(args['target']),args['list_type'])
                elif action=='database_info':result=adapter.database_info()
                elif action=='capture':result=adapter.capture(Path(args['path']))
                elif action=='feature_probe':result=adapter.feature_probe(Path(args['folder']))
                elif action=='signal_probe':
                    from pcsbridge.native_probes import signal_probe
                    result=signal_probe(adapter,Path(args['folder']))
                elif action=='routing_probe':
                    from pcsbridge.native_probes import routing_probe
                    result=routing_probe(adapter,Path(args['folder']))
                elif action=='fanout_probe':
                    from pcsbridge.native_probes import fanout_probe
                    result=fanout_probe(adapter,Path(args['folder']))
                elif action=='native_connection_probe':
                    from pcsbridge.connection_probe import probe
                    result=probe(adapter,Path(args['folder']))
                elif action=='native_template_probe':
                    from pcsbridge.v17_template_probe import probe
                    result=probe(adapter,Path(args['folder']))
                elif action=='native_measurement_matrix':
                    from pcsbridge.measurement_matrix import probe
                    result=probe(adapter,Path(args['folder']))
                elif action=='net_review_prepare':
                    from pcsbridge.net_review import prepare
                    result=prepare(adapter,Path(args['source']),args['spec'],Path(args['folder']))
                elif action=='net_review_finish':
                    from pcsbridge.net_review import finish
                    result=finish(adapter,Path(args['source']),args['spec'],Path(args['folder']),args['stage_sha256'])
                elif action=='net_review_restore':
                    from pcsbridge.net_review import restore_stage
                    result=restore_stage(adapter,Path(args['source']),args['spec'],Path(args['folder']),args['artifacts'])
                elif action=='build_reference':
                    from pcsbridge.reference_native import build
                    result=build(adapter,args['spec'],args['files'],Path(args['target']))
                elif action=='format_reference_texts':
                    from pcsbridge.reference_texts import format_copy
                    result=format_copy(adapter,Path(args['source']),Path(args['snapshot']),args['edits'],Path(args['target']))
                else:raise BridgeError('UNKNOWN_OPERATION','Operation is not in the native allowlist.')
                result['worker_environment']=worker_environment
                response={'id':request['id'],'result':result}
            except BridgeError as e:response={'id':request.get('id'),'error':e.as_dict()}
            except Exception as e:
                traceback.print_exc(file=sys.stderr)
                response={'id':request.get('id'),'error':{'code':'NATIVE_ERROR','message':str(e),
                          'details':{'type':type(e).__name__,'hresult':getattr(e,'hresult',None)},'retryable':False}}
            print(json.dumps(response,ensure_ascii=False),flush=True)
    finally:
        if adapter:adapter.disconnect()
        pythoncom.CoUninitialize()

if __name__=='__main__':main()
