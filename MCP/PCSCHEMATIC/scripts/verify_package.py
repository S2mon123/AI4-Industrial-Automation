"""Verify every distribution file against the candidate's source manifest."""
import hashlib,json
from pathlib import Path

def main():
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/'SOURCE_MANIFEST.json').read_text('utf8'))
    for name,expected in manifest['files'].items():
        relative=Path(name)
        if relative.is_absolute() or '..' in relative.parts:raise SystemExit('Invalid manifest path')
        path=root/relative
        if not path.is_file() or any(p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&0x400 for p in [path,*list(path.parents)[:len(relative.parts)-1]]):raise SystemExit('Missing or redirected file: '+name)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise SystemExit('File digest mismatch: '+name)
    print(json.dumps({'status':'PASS','version':manifest['version'],'files_verified':len(manifest['files']),'manifest_sha256':hashlib.sha256((root/'SOURCE_MANIFEST.json').read_bytes()).hexdigest()}))

if __name__=='__main__':main()
