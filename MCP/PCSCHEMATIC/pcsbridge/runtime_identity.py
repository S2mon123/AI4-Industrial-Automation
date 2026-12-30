"""Detect source replacement during a running local service; never hot-reload native logic."""
import hashlib,json
from pathlib import Path
from .errors import BridgeError

ROOT=Path(__file__).resolve().parents[1]

def capture():
    files=[ROOT/n for n in ('cli.py','start_mcp.py','native_worker.py','pyproject.toml','requirements.lock','docs/TOOLS.json')]
    files.extend(p for p in (ROOT/'pcsbridge').iterdir() if p.suffix in ('.py','.ps1'))
    files.extend(ROOT/n for n in ('native-module/EngiAxisV17Reports.lpr','native-module/module.json','native-module/prebuilt/EngiAxisV17Reports.dll') if (ROOT/n).is_file())
    hashes={str(p.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    checksum=hashlib.sha256(json.dumps(hashes,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return {'source_sha256':checksum,'files':hashes}

class RuntimeIdentity:
    def __init__(self):self.loaded=capture()
    def check(self):
        current=capture()
        if current!=self.loaded:raise BridgeError('RUNTIME_SOURCE_CHANGED','Source differs from this process startup fingerprint. Restart the service; no native command was sent.')
        return self.loaded['source_sha256']
