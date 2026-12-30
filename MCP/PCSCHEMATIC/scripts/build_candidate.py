"""Create and verify a local plugin-only candidate; never publish vendor files or cases."""
import argparse,hashlib,json,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(root))
from pcsbridge import __version__
parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);args=parser.parse_args()
target=Path(args.output)
if not target.is_absolute() or target.exists():raise SystemExit('An absolute new output ZIP path is required.')
approved=json.loads((root/'SOURCE_MANIFEST.json').read_text('utf8'))['files']
files={name for name in approved if (root/name).is_file()}
files.update(str(p.relative_to(root)).replace('\\','/') for folder in ('pcsbridge','tests','scripts') for p in (root/folder).glob('*') if p.suffix in ('.py','.ps1'))
files.update(str(p.relative_to(root)).replace('\\','/') for p in (root/'docs').glob('*.md'))
for folder in ('examples','integration','skills','.codex-plugin'):
    if (root/folder).is_dir():files.update(str(p.relative_to(root)).replace('\\','/') for p in (root/folder).rglob('*') if p.is_file() and p.suffix.lower() in ('.json','.md','.svg'))
files.update({'.mcp.json','requirements.txt','.gitignore'})
files.add('legacy/PROVENANCE.json')
native_allowed={'native-module/EngiAxisV17Reports.lpr','native-module/module.json','native-module/README.md','native-module/FPC-RTL-LICENSE.txt','native-module/FPC-RTL-EXCEPTION.txt','native-module/prebuilt/EngiAxisV17Reports.dll'}
files.update(native_allowed)
excluded={'pcsbridge/private_typelib.py','pcsbridge/preview_release.py','pcsbridge/native_inprocess.py','pcsbridge/measurement_probe.py','pcsbridge/connection_probe_v17.py'}
files-=excluded
files.add('scripts/build_candidate.py')
for name in files:
    if name.startswith(('runtime/','workspace/','evidence/','research/','tools-private/')) or Path(name).suffix.lower() in ('.exe','.tlb','.mdb','.pro','.pdf','.sym') or (Path(name).suffix.lower()=='.dll' and name!='native-module/prebuilt/EngiAxisV17Reports.dll'):
        raise SystemExit('Private/vendor artifact refused: '+name)
from pcsbridge.native_report_module import verified_binary
verified_binary()
def digest(data):return hashlib.sha256(data).hexdigest()
hashes={name:digest((root/name).read_bytes()) for name in sorted(files)}
manifest={'version':__version__,'baseline':'V17.0.2.56','release_status':'local-candidate-unpublished','station_acceptance':'PARTIAL','files':hashes}
(root/'SOURCE_MANIFEST.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n','utf8')
manifest_raw=(root/'SOURCE_MANIFEST.json').read_bytes()
target.parent.mkdir(parents=True,exist_ok=True);temp=target.with_suffix('.building')
if temp.exists():raise SystemExit('Previous incomplete package exists; preserve/review it first.')
with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
    for name,expected in hashes.items():
        raw=(root/name).read_bytes()
        if digest(raw)!=expected:raise SystemExit('Source changed while packing: '+name)
        archive.writestr(name,raw)
    archive.writestr('SOURCE_MANIFEST.json',manifest_raw)
with zipfile.ZipFile(temp) as archive:
    if set(archive.namelist())!=set(hashes)|{'SOURCE_MANIFEST.json'}:raise SystemExit('ZIP file set mismatch.')
    for name,expected in hashes.items():
        if digest(archive.read(name))!=expected:raise SystemExit('ZIP digest mismatch: '+name)
for name,expected in hashes.items():
    if digest((root/name).read_bytes())!=expected:raise SystemExit('Source changed after packing: '+name)
temp.rename(target)
receipt={'file':str(target),'sha256':digest(target.read_bytes()),'bytes':target.stat().st_size,'files_verified':len(hashes)+1,'source_manifest_sha256':digest(manifest_raw),'publication':'none'}
target.with_suffix('.sha256').write_text(receipt['sha256']+'  '+target.name+'\n','ascii')
target.with_suffix('.receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),'utf8')
print(json.dumps(receipt,ensure_ascii=False))
