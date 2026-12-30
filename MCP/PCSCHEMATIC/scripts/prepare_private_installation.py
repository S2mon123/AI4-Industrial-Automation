"""Create a task-owned full vendor copy; never install/register/patch vendor binaries."""
import argparse,hashlib,json,re,shutil,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from pcsbridge.config import local_path
from pcsbridge.discovery import file_evidence
from pcsbridge.installation import MARKER

def rewrite_ini(raw, source, target, *, main=False):
    encoding='utf16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf8'
    try:text=raw.decode(encoding)
    except UnicodeDecodeError:
        if main:raise SystemExit('Unsupported main INI encoding; original installation was preserved.')
        return raw
    text=text.replace(str(source),str(target))
    if main:
        text=re.sub(r'(?mi)^AutoSaveOn=Yes(?=\r?$)','AutoSaveOn=No',text)
        text,count=re.subn(r'(?mi)^CacheDirectory=[^\r\n]*',lambda m:'CacheDirectory=%SYSDIR%CACHE\\SYMBOLS\\',text)
        if count!=1:raise SystemExit('Expected exactly one vendor CacheDirectory setting; preserve copy for review.')
    return text.encode(encoding)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source-exe',required=True);parser.add_argument('--destination',required=True)
    args=parser.parse_args();source=local_path(args.source_exe,exists=True);target=local_path(args.destination)
    if target.exists():raise SystemExit('Destination already exists; refusing to overwrite it.')
    if source.parent in target.parents or target in source.parents:raise SystemExit('Source installation and destination must be disjoint.')
    evidence=file_evidence(source)
    if evidence['major']!=17 or not evidence['typelib']:raise SystemExit('An original V17 executable with adjacent type library is required.')
    if any(x.casefold() in ('patched','crack','keygen') for x in source.parts):raise SystemExit('Altered-binary locations are refused.')
    files=[p for p in source.parent.rglob('*') if p.is_file()]
    for p in files:local_path(p,exists=True)
    required=sum(p.stat().st_size for p in files)+128*1024*1024
    parent=next(p for p in (target.parent,*target.parent.parents) if p.exists())
    if shutil.disk_usage(parent).free<required:raise SystemExit('Destination has insufficient space for the private vendor copy.')
    shutil.copytree(source.parent,target)
    for p in target.rglob('*.ini'):
        p.write_bytes(rewrite_ini(p.read_bytes(),source.parent,target,main=p.name.casefold()=='pcscad.ini'))
    (target/'CACHE/SYMBOLS').mkdir(parents=True,exist_ok=True)
    copied=target/source.name
    if hashlib.sha256(copied.read_bytes()).hexdigest()!=evidence['sha256']:raise SystemExit('Private binary checksum mismatch.')
    lib=source.with_suffix('.tlb');copiedlib=copied.with_suffix('.tlb')
    h=hashlib.sha256(lib.read_bytes()).hexdigest()
    if hashlib.sha256(copiedlib.read_bytes()).hexdigest()!=h:raise SystemExit('Type library checksum mismatch.')
    record={'schema':'pcs-private-installation-1','purpose':'task-owned-vendor-copy','source_executable':str(source),
            'executable_sha256':evidence['sha256'],'typelib_sha256':h,'version':evidence['version'],'cache_directory':str(target/'CACHE/SYMBOLS')}
    (target/MARKER).write_text(json.dumps(record,ensure_ascii=False,indent=2),'utf8')
    print(json.dumps({'private_executable':str(copied),'source_unchanged':True,'record':record},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
