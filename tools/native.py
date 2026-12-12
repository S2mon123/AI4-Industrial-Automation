"""Run only with a local V21 installation. Never selects a running Portal session."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1] / 'MCP'


def digest(folder):
    return {p.relative_to(folder):hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('*') if p.is_file()}


async def run(fixture):
    plc = fixture is None
    module = ROOT / ('Siemens-TIA-PLC' if plc else 'Siemens-TIA-HMI')
    env = {'SIEMENS_TIA_V21_ROOT':os.environ['SIEMENS_TIA_V21_ROOT']}
    if plc:
        env['SIEMENS_PLC_MODE'] = 'create'
    else:
        folder = fixture.resolve(strict=True)
        if folder.parent != Path(tempfile.gettempdir()).resolve() or not folder.name.startswith('IA-HMI-'):
            raise ValueError('Supply the synthetic Fixture output directory')
        project = (folder/'ClassicTest/ClassicTest.ap21').resolve(strict=True)
        env['SIEMENS_HMI_TEST_PROJECT'] = str(project)
        before = digest(project.parent)
    params = StdioServerParameters(command=sys.executable,args=[str(module/'start_mcp.py')],env=env)
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as s:
            await s.initialize()
            if plc:
                src = module/'examples/v21-lad/offline-example.json'
                dest = Path(tempfile.mkdtemp(prefix='IA-PLC-'))/'new'
                reply = await s.call_tool('plc_lad_build_offline',dict(planPath=str(src),outputDirectory=str(dest)))
                assert not reply.isError,reply.content
                report = json.loads((dest/'report.json').read_text(encoding='utf-8-sig'))
                assert report['status']=='saved' and report['seed'] is None
                for key in ('hardwareCompile','softwareCompile'):
                    print(report[key]); assert 'errors=0' in report[key].splitlines()[0].split()
                assert report['readback'] and all(x['normalizedBodyMatches'] and Path(x['file']).is_file() for x in report['readback'])
                assert len(report['tagReadback'])==len(json.loads(src.read_bytes())['tags']) and list((dest/'project').rglob('*.ap21'))
                print('PASS native LAD',dest)
                return
            bad = folder/'invalid.xml'
            bad.write_text('<Document/>')
            args = dict(projectPath=str(project),kind='screen',importPath=str(bad))
            rejected = await s.call_tool('Hmi_ImportScreen',args)
            assert rejected.isError and rejected.structuredContent['status']=='NATIVE_ERROR', rejected.content
            assert before == digest(project.parent)
            print('PASS invalid screen rejected; source unchanged',flush=True)
            screen = folder/'NativeSample.xml'
            if not screen.exists():
                screen.write_text('<Document><Engineering version="V21"/><Hmi.Screen.Screen ID="0" CompositionName="Screens"><AttributeList><Name>NativeSample</Name><Number>91</Number></AttributeList></Hmi.Screen.Screen></Document>')
            args.update(importPath=str(screen),overwrite=True)
            reply = await s.call_tool('Hmi_ImportScreen',args)
            assert before==digest(project.parent), 'source changed'
            if reply.isError and 'A start screen has not been configured' in reply.content[0].text:
                print('BLOCKED: in the synthetic ClassicTest panel set Runtime settings > Start screen = Home, save and close. No source change by the bridge.')
                return False
            assert not reply.isError,reply.content
            outcome = json.loads(reply.content[0].text)
            copy = Path(outcome['project'])
            assert 'errors=0' in outcome['compile'].splitlines()[0].split()
            assert copy.is_file() and copy!=project and before==digest(project.parent)
            print('PASS',outcome['compile'].splitlines()[0], 'copy saved, source unchanged',copy)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--hmi-fixture', type=Path)
    if asyncio.run(run(cli.parse_args().hmi_fixture)) is False:
        raise SystemExit(2)
