"""Static distribution/entry contract audit. Does not register a host or contact CAD."""
import hashlib,json,tomllib,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R))
def main():
    metadata=tomllib.loads((R/'pyproject.toml').read_text('utf8'));project=metadata['project'];catalog=json.loads((R/'catalog.json').read_text('utf8'))['modules'][0]
    from pcsbridge import __version__
    assert project['version']==catalog['version']==__version__
    assert catalog['distribution']==project['name'] and catalog['requirements']=='requirements.txt'
    assert (R/'skills/pcschematic-v17/SKILL.md').is_file()
    mcp=json.loads((R/'.mcp.json').read_text('utf8'))['mcpServers']['pcschematic-v17']
    assert mcp['command']=='./.venv/Scripts/python.exe' and mcp['cwd']=='.'
    assert './scripts/mcp_entry.py' in mcp['args']
    assert catalog['argv']==['{python}','-u','{module}/'+metadata['tool']['engiaxis']['entry']] and catalog['cwd']=='{module}'
    assert 'PCSCHEMATIC_CONFIG' in catalog['environment']
    contracts=json.loads((R/'docs/TOOLS.json').read_text('utf8'))['operations'];assert len(contracts)==46 and {'edit_page_texts','create_mechanical_layout','create_pneumatic_diagram','export_design_inventory','regenerate_reports'}<=set(contracts)
    manifest=json.loads((R/'SOURCE_MANIFEST.json').read_text('utf8'))
    from pcsbridge.native_report_module import verified_binary
    original_binary,native_manifest=verified_binary()
    forbidden=[n for n in manifest['files'] if n.startswith(('runtime/','workspace/','evidence/','research/','vendor-private/','tools-private/')) or Path(n).suffix.lower() in ('.exe','.tlb','.mdb','.sym','.pro','.pdf') or (Path(n).suffix.lower()=='.dll' and n!='native-module/prebuilt/EngiAxisV17Reports.dll')]
    assert not forbidden,forbidden
    private_hits=[]
    for name in manifest['files']:
        if Path(name).suffix.lower() not in ('.py','.ps1','.json','.md','.toml','.txt'):continue
        text=(R/name).read_text('utf-8-sig')
        normalized=text.replace('\\','/').casefold()
        if any(v.as_posix().casefold() in normalized for v in (Path.home(),R)):private_hits.append(name)
    assert not private_hits,private_hits
    print(json.dumps({'status':'PASS','version':project['version'],'public_tools':len(contracts),'wrappers':['AI4 source catalog','MCP stdio','CLI'],'formal_EngiAxis_Suite_runtime_registration':'NOT RUN - separate source/profile integration and maintainer review required','native_acceptance':'See public acceptance summary; static audit is not a native test','private_path_hits':private_hits,'vendor_file_hits':forbidden}))
if __name__=='__main__':main()
