"""Black-box acceptance against a single extracted module, without a controller."""
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
from threading import Thread
from time import monotonic
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib


@contextmanager
def client(entry, cwd, version, extra, args=()):
    clean = {k:v for k,v in os.environ.items() if not k.upper().startswith('SIEMENS_') and k.lower() != 'tiaportallocation'}
    start = monotonic()
    cmd = [str(entry), *args] if entry.suffix=='.exe' else [sys.executable, str(entry), *args]
    with subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**clean, **extra}) as child:
        lines = Queue()
        errors = []
        reader = Thread(target=lambda: [lines.put(line) for line in child.stdout], daemon=True)
        log = Thread(target=lambda: errors.append(child.stderr.read()), daemon=True)
        reader.start()
        log.start()
        counter = 0

        def send(method, params, reply=True):
            nonlocal counter
            counter += 1
            request = dict(jsonrpc='2.0', method=method, params=params)
            if reply:
                request['id'] = counter
            child.stdin.write(json.dumps(request).encode()+b'\n')
            child.stdin.flush()
            if reply:
                response = json.loads(lines.get(timeout=15))
                assert response['jsonrpc']=='2.0' and response['id']==counter and 'result' in response, response
                return response['result']

        def call(name, **kwargs):
            reply = send('tools/call',dict(name=name, arguments=kwargs))
            if name.endswith('health') and 'structuredContent' not in reply:
                reply['structuredContent'] = json.loads(reply['content'][0]['text'])
            return reply
        try:
            protocol = '2025-06-18'
            init = send('initialize',dict(protocolVersion=protocol, capabilities={},clientInfo={'name':'accept','version':'1'}))
            assert init['protocolVersion']==protocol and init['serverInfo']['version'].startswith(version), init
            send('notifications/initialized',{},False)
            listed = send('tools/list',{})['tools']
            elapsed = monotonic()-start
            assert elapsed < 5, elapsed
            names = {t['name'] for t in listed}
            assert listed and len(names)==len(listed)
            yield names, call, listed
            end = monotonic()
            child.stdin.close()
            assert child.wait(timeout=5)==0
            reader.join(1)
            assert not reader.is_alive() and lines.empty()
            print(entry.name, len(names), 'tools, list %.2fs, EOF %.2fs' % (elapsed, monotonic()-end), flush=True)
        except BaseException:
            if child.poll() is None:
                child.kill()
            log.join(1)
            if errors:
                print(errors[0].decode(errors='replace')[-1400:],file=sys.stderr)
            raise


def test(root, temp):
    meta = tomllib.loads((root/'pyproject.toml').read_text(encoding='utf-8'))
    spec = meta['tool']['engiaxis']
    version = meta['project']['version']
    entry = root/spec['entry']
    health = spec['health']
    def run(env, args=()):
        return client(entry,temp,version,env,args)
    if health=='upper_health':
        with run({}) as (names,call,_):
            assert call(health)['structuredContent']['status']=='OFFLINE' and 'upper_apply_writes' not in names
            reply = call('upper_new_winforms_starter',output_directory=str(temp/'starter'))
            assert (temp/'starter/UpperComputerStarter.csproj').is_file(),reply
        path = temp/'bad.json'
        for content,status in [(None,'PROFILE_MISSING'),('{','PROFILE_INVALID'),('{}','CONTRACT_MISSING')]:
            if content is not None:
                path.write_text(content)
            with run({'SIEMENS_UPPER_PROFILE':str(path),'SIEMENS_UPPER_MODE':'write'}) as (names,call,_):
                assert names=={health} and call(health)['structuredContent']['status']==status
        with run({'SIEMENS_UPPER_PROFILE':str(path)},['--profile',str(root/'examples/profile.json')]) as (_,call,_):
            assert call(health)['structuredContent']['status']=='CONFIGURED'
        return
    plc = 'plc' in health
    offline = {'SIEMENS_TIA_V21_ROOT':str(temp/'absent')}
    tools = json.loads((root/'tools.json').read_bytes())
    with run(offline) as (names,call,listed):
        assert len(names)==len(tools)+1 and listed[1:]==tools
        assert call(health)['structuredContent']['status']=='TIA_NOT_FOUND'
        reply = call('plc_software_summary') if plc else call('Hmi_List')
        assert reply['isError'] and reply['structuredContent']['status']=='TIA_NOT_FOUND',reply
        if plc:
            params = dict(designPath=str(root/'examples/direction-design.json'),outputDirectory=str(temp/'new report'))
            assert call('plc_build_lad_design',**params)['structuredContent']['status']=='ACCESS_DENIED'
            response = call('plc_check_lad_design',**params)
            assert not response.get('isError') and (temp/'new report/lad-plan.json').exists(),response
            assert call('plc_check_lad_design',**params)['isError']
    target,other = [temp/k/'same.ap21' for k in ('one','two')]
    for path in (target,other):
        path.parent.mkdir()
        path.write_bytes(b'fixture')
    env = dict(offline, SIEMENS_PLC_MODE='write', SIEMENS_PLC_TEST_PROJECT=str(target),SIEMENS_HMI_TEST_PROJECT=str(target))
    with run(env) as (_,call,_):
        reply = (call('plc_rebuild_open_project',projectPath=str(other),manifestPath='unused',outputDirectory='unused',portalId=1)
                 if plc else call('Hmi_SaveProject',projectPath=str(other)))
        assert reply['structuredContent']['status']=='ACCESS_DENIED',reply
        assert all(p.read_bytes()==b'fixture' for p in (target,other))
    if plc:
        with run(dict(env,SIEMENS_PLC_MODE='create')) as (_,call,_):
            assert call('plc_save_project')['structuredContent']['status']=='ACCESS_DENIED'
    if os.getenv('SIEMENS_TIA_V21_ROOT'):
        with run({'SIEMENS_TIA_V21_ROOT':os.environ['SIEMENS_TIA_V21_ROOT']}) as (_,call,_):
            reply=call(health)
            assert reply['structuredContent']['status']=='API_LOADED',reply
    exe = next((root/'prebuilt').glob('*.exe'))
    native_env = dict(env, SIEMENS_TIA_V21_ROOT=os.environ.get('SIEMENS_TIA_V21_ROOT',offline['SIEMENS_TIA_V21_ROOT']))
    with client(exe,temp,version,native_env) as (_,call,listed):
        assert sorted(listed,key=lambda t:t['name'])==tools
        if os.getenv('SIEMENS_TIA_V21_ROOT'):
            denied = (call('plc_rebuild_open_project',projectPath=str(other),manifestPath='unused',outputDirectory='unused',portalId=1)
                      if plc else call('Hmi_SaveProject',projectPath=str(other)))
            assert 'Explicit' in denied['content'][0]['text'], denied
            assert all(p.read_bytes()==b'fixture' for p in (target,other))
    exe.write_bytes(b'invalid')
    with run(offline) as (_,call,_):
        assert call(health)['structuredContent']['status']=='BRIDGE_INVALID'
    exe.unlink()
    with run(offline) as (names,call,_):
        assert len(names)==len(tools)+1 and call(health)['structuredContent']['status']=='BRIDGE_MISSING'


if __name__=='__main__':
    source = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='独立 MCP ') as t:
        base = Path(t)
        module = shutil.copytree(source, base/'单独 module', ignore=shutil.ignore_patterns('runtime','__pycache__','bin','obj','.venv'))
        test(module,base)
        print('PASS',source.name)
