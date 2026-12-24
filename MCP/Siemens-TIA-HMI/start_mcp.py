"""Standalone stdio frontend. Native engineering runs only on demand."""
import asyncio
import re
import hashlib
import json
import os
from pathlib import Path
import sys
import tomllib

import anyio
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

ROOT = Path(__file__).resolve().parent
META = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
NAME = META['project']['name']
VERSION = META['project']['version']
HEALTH = META['tool']['engiaxis']['health']
PLC = NAME.endswith('-plc')
BUNDLE = ROOT / 'prebuilt'
EXE = BUNDLE / ('SiemensPlcMcp.exe' if PLC else 'TiaHmiMcp.exe')
NATIVE = [types.Tool.model_validate(t) for t in json.loads((ROOT / 'tools.json').read_bytes())]
SERVER = Server(NAME, version=VERSION)
CREATE = {'plc_build_lad_design', 'plc_build_logic_plan', 'plc_lad_build_offline', 'plc_rebuild_blank', 'plc_build_scl_offline'}
WRITE = {'plc_compile_report', 'plc_compile', 'plc_compile_block', 'plc_save_project', 'plc_create_tag', 'plc_delete_tag',
         'plc_update_tag', 'plc_import_block_xml', 'plc_import_block_source', 'plc_import_tag_table',
         'plc_rebuild_open_project', 'Hmi_ImportScreen', 'Hmi_SaveProject', 'Hmi_Compile'}
OFFLINE = {'plc_check_lad_design', 'plc_lad_render_plan', 'plc_analyze_logic_plan'}
TARGET = 'SIEMENS_PLC_TEST_PROJECT' if PLC else 'SIEMENS_HMI_TEST_PROJECT'
MODE = os.getenv('SIEMENS_PLC_MODE', 'read') if PLC else ('test' if os.getenv(TARGET) else 'read')
HINTS = {
    'BRIDGE_MISSING': 'Restore the full prebuilt directory from this module version.',
    'BRIDGE_INVALID': 'Reinstall an intact module. Check bridge.json and SHA-256.',
    'PLATFORM_UNSUPPORTED': 'Use Windows x64 and .NET Framework 4.8.',
    'TIA_NOT_FOUND': 'Select the V21 Portal root using SIEMENS_TIA_V21_ROOT.',
    'API_MISMATCH': 'Check the local V21 net48 Openness assemblies and installed products.',
    'BRIDGE_FAILED': 'Check .NET Framework 4.8, dependencies and application permissions.',
    'BRIDGE_TIMEOUT': 'Check the operation outcome before retrying. No automatic retry.',
    'ACCESS_DENIED': 'Check mode and the exact authorized test AP21. No changes attempted.',
    'PROJECT_NOT_OPEN': 'Open the exact project and check the Portal process selection.',
    'OPENNESS_ACCESS_DENIED': 'Check Openness group membership and local approval.',
    'NATIVE_ERROR': 'Check the selected object, input, output destination and TIA diagnostics.',
}


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify():
    if not EXE.is_file():
        return 'BRIDGE_MISSING'
    try:
        spec = json.loads((ROOT/'bridge.json').read_bytes())
        if spec['version'] != VERSION or spec['executable'] != EXE.name or spec['tools_sha256'] != checksum(ROOT/'tools.json'):
            return 'BRIDGE_INVALID'
        expected = spec['sha256']
        if EXE.name not in expected or {p.name for p in BUNDLE.iterdir() if p.is_file()} != expected.keys():
            return 'BRIDGE_INVALID'
        if any(checksum(BUNDLE/n) != h for n,h in expected.items()):
            return 'BRIDGE_INVALID'
    except (OSError, ValueError, KeyError, TypeError):
        return 'BRIDGE_INVALID'
    if sys.platform != 'win32':
        return 'PLATFORM_UNSUPPORTED'
    return 'VERIFIED'


def portal_root():
    for key in ('SIEMENS_TIA_V21_ROOT', 'TiaPortalLocation'):
        if key in os.environ:
            return Path(os.environ[key])
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Siemens\Automation\_InstalledSW\TIAP21\Global',
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as reg:
            return Path(winreg.QueryValueEx(reg, 'Path')[0])
    except OSError:
        return Path(os.getenv('ProgramW6432', os.getenv('ProgramFiles', ''))) / 'Siemens/Automation/Portal V21'


def environment(root):
    env = {k: os.environ[k] for k in ('SystemRoot','TEMP','TMP','USERPROFILE','ProgramFiles','ProgramData',
           'LOCALAPPDATA','APPDATA','PATH','COMSPEC','ProgramFiles(x86)','ProgramW6432','USERNAME','USERDOMAIN',TARGET) if k in os.environ}
    env['SIEMENS_TIA_V21_ROOT'] = str(root)
    if PLC:
        env['SIEMENS_PLC_MODE'] = MODE
        env['SIEMENS_PLC_PLAN_PYTHON'] = os.getenv('SIEMENS_PLC_PLAN_PYTHON', sys.executable)
    return env


async def probe(root):
    if not root.is_absolute() or not (root/'PublicAPI/V21/net48').is_dir():
        return 'TIA_NOT_FOUND'
    try:
        with anyio.fail_after(6):
            check = await anyio.run_process([str(EXE), '--api-check'], cwd=BUNDLE, env=environment(root), check=False)
        return {0:'API_LOADED', 2:'API_MISMATCH', 3:'API_MISMATCH'}.get(check.returncode, 'BRIDGE_FAILED')
    except TimeoutError:
        return 'BRIDGE_TIMEOUT'
    except OSError:
        return 'BRIDGE_FAILED'


def authorized(name, args):
    if name in CREATE:
        return PLC and MODE == 'create'
    if name not in WRITE:
        return True
    path = Path(os.getenv(TARGET, ''))
    requested = Path(args.get('projectPath', str(path)))
    return (MODE == ('write' if PLC else 'test') and path.is_absolute() and path.is_file()
            and path.suffix.lower() == '.ap21' and requested.is_absolute() and requested == path)


def result(code, failed=False, **fields):
    data = dict(status=code, **fields)
    if code in HINTS:
        data['hint'] = HINTS[code]
    return types.CallToolResult(isError=failed, structuredContent=data,
        content=[types.TextContent(type='text', text=json.dumps(data, ensure_ascii=False))])


@SERVER.list_tools()
async def tools():
    return [types.Tool(name=HEALTH, description='Verify bridge integrity and local V21 API without attaching to a project.',
                       inputSchema={'type':'object','properties':{},'additionalProperties':False}), *NATIVE]


async def forward(name, args, root):
    params = StdioServerParameters(command=str(EXE), cwd=str(BUNDLE), env=environment(root))
    try:
        with anyio.fail_after(600):
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as session:
                    with anyio.fail_after(10):
                        await session.initialize()
                    reply = await session.call_tool(name, args)
    except TimeoutError:
        return result('BRIDGE_TIMEOUT', True)
    except ExceptionGroup as exc:
        timed_out, _ = exc.split(TimeoutError)
        return result('BRIDGE_TIMEOUT' if timed_out else 'BRIDGE_FAILED', True)
    except Exception:
        return result('BRIDGE_FAILED', True)
    text = '\n'.join(c.text for c in reply.content if c.type == 'text')
    if reply.isError or text.startswith('ERROR'):
        if 'Open the exact' in text or 'must be open' in text:
            return result('PROJECT_NOT_OPEN', True)
        if 'access denied' in text.lower() or 'not authorized' in text.lower():
            return result('OPENNESS_ACCESS_DENIED', True)
        detail = re.sub(r'(?i)(?:[a-z]:[\\/]|\\\\)[^\n|]+', '<local path>', text)
        return result('NATIVE_ERROR', True, detail=detail[:1200])
    # Compiler transport success does not imply a successful engineering compilation.
    if name in {'plc_compile', 'plc_compile_block', 'plc_compile_report'}:
        try:
            report = json.loads(text)
        except ValueError:
            header = re.match(r'^state=(\w+) errors=(\d+) warnings=(\d+)', text)
            report = dict(state=header[1], errors=int(header[2]), warnings=int(header[3]), diagnostics=text) if header else None
        if isinstance(report, dict) and (report.get('errors', 0) or report.get('state') == 'Error'):
            return result('COMPILE_FAILED', True, compilation=report)
    return reply


@SERVER.call_tool()
async def call(name, arguments):
    if name != HEALTH and name not in {t.name for t in NATIVE}:
        return result('UNKNOWN_TOOL', True)
    if not authorized(name, arguments):
        return result('ACCESS_DENIED', True)
    state = verify()
    root = portal_root() if state == 'VERIFIED' else None
    if root is not None and name not in OFFLINE:
        state = await probe(root)
    if name == HEALTH:
        return result(state, module=NAME, version=VERSION, mode=MODE, project='NOT_CHECKED',
                      openness_access='NOT_CHECKED', native_tools=len(NATIVE))
    if state not in ('VERIFIED','API_LOADED'):
        return result(state, True)
    async with gate:
        return await forward(name, arguments, root)


async def main():
    global gate
    gate = asyncio.Lock()
    async with stdio_server() as streams:
        await SERVER.run(*streams, SERVER.create_initialization_options())


if __name__ == '__main__':
    asyncio.run(main())
