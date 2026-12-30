import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from .errors import BridgeError

REPARSE = 0x400

def local_path(path, *, exists=False):
    p = Path(path)
    if not p.is_absolute() or str(p).startswith(('\\\\', '//')) or '..' in p.parts:
        raise BridgeError('PATH_REFUSED', 'An absolute local path without parent traversal is required.')
    for part in [*reversed(p.parents), p]:
        if part.exists() and (part.is_symlink() or getattr(part.lstat(), 'st_file_attributes', 0) & REPARSE):
            raise BridgeError('PATH_REFUSED', 'Reparse points are refused.', details={'path': str(part)})
    if exists and not p.exists():
        raise BridgeError('NOT_FOUND', 'Path does not exist.', details={'path': str(p)})
    return p.resolve()

@dataclass(frozen=True)
class Config:
    workspace: Path
    runtime: Path
    roots: tuple[Path, ...] = ()
    executable: Path | None = None
    expected_major: int = 17
    allow_write: bool = False
    timeout: float = 20
    native_launch: bool = False

    @classmethod
    def load(cls, filename=None):
        filename=filename or os.environ.get('PCSCHEMATIC_CONFIG')
        d = json.loads(local_path(filename, exists=True).read_text('utf-8-sig')) if filename else {}
        w = d.get('workspace') or os.environ.get('PCSCHEMATIC_MCP_WORKSPACE')
        if not w:
            raise BridgeError('WORKSPACE_REQUIRED', 'Set an explicit isolated workspace.')
        w = local_path(w, exists=True)
        if not w.is_dir(): raise BridgeError('PATH_REFUSED', 'Workspace must be a directory.')
        runtime = local_path(d.get('runtime') or os.environ.get('PCSCHEMATIC_RUNTIME') or str(w / '.pcs-runtime'))
        exe = d.get('executable') or os.environ.get('PCSCHEMATIC_EXE')
        roots = d.get('installation_roots', [])
        if os.environ.get('PCSCHEMATIC_ROOT'): roots.append(os.environ['PCSCHEMATIC_ROOT'])
        major = d.get('expected_major', int(os.environ.get('PCSCHEMATIC_MAJOR', '17')))
        if type(major) is not int or major!=17:
            raise BridgeError('VERSION_UNSUPPORTED', 'This candidate supports native V17 only; other majors are not accepted as a development or acceptance baseline.')
        timeout = d.get('timeout', 20)
        if isinstance(timeout, bool) or not isinstance(timeout, (int,float)) or not 1 <= timeout <= 1200:
            raise BridgeError('INVALID_ARGUMENT', 'Timeout must be between 1 and 1200 seconds.')
        allow = d.get('allow_write', False)
        if type(allow) is not bool: raise BridgeError('INVALID_ARGUMENT', 'allow_write must be boolean.')
        result = cls(w, runtime, tuple(local_path(x, exists=True) for x in roots),
                     local_path(exe, exists=True) if exe else None, major, allow, timeout, d.get('native_launch',False))
        if type(result.native_launch) is not bool:
            raise BridgeError('INVALID_ARGUMENT', 'native_launch must be boolean.')
        for root in (*result.roots, *((result.executable.parent,) if result.executable else ())):
            if w == root or w in root.parents or root in w.parents:
                raise BridgeError('WORKSPACE_CONFLICT', 'Workspace and installation must be disjoint.')
            if runtime == root or root in runtime.parents:
                raise BridgeError('WORKSPACE_CONFLICT', 'Runtime must be outside the installation.')
        runtime.mkdir(parents=True, exist_ok=True)
        return result

    def path(self, relative, *, must_exist=True, write=False):
        if not isinstance(relative, str) or len(relative)>512 or ':' in relative or '\x00' in relative:
            raise BridgeError('PATH_REFUSED', 'A workspace-relative path is required.')
        p = Path(relative)
        if p.is_absolute() or '..' in p.parts or not p.parts:
            raise BridgeError('PATH_REFUSED', 'A workspace-relative path without traversal is required.')
        p = local_path(self.workspace / p, exists=must_exist)
        if self.workspace not in p.parents: raise BridgeError('PATH_REFUSED', 'Path escapes workspace.')
        if p.exists() and p.is_file():
            s = p.stat()
            if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
                raise BridgeError('PATH_REFUSED', 'Only regular files with one link are accepted.')
        if write:
            self.writable()
            # Input trees are immutable even inside an authorized workspace.
            if p.relative_to(self.workspace).parts[0].casefold() not in ('outputs','plans'):
                raise BridgeError('WRITE_REFUSED', 'Writes are restricted to outputs/ and plans/.')
        return p

    def writable(self):
        marker = self.workspace / '.pcs-isolated-workspace.json'
        if not self.allow_write or not marker.is_file():
            raise BridgeError('READ_ONLY', 'Writes require allow_write and an initialized isolated workspace.')
        data=json.loads(local_path(marker, exists=True).read_text('utf-8-sig'))
        if data.get('purpose') != 'disposable-pcs-workspace':
            raise BridgeError('WRITE_REFUSED', 'Invalid isolated workspace marker.')

    def worker_dict(self):
        return {'workspace':str(self.workspace),'runtime':str(self.runtime),
                'installation_roots':[str(x) for x in self.roots],
                'executable':str(self.executable) if self.executable else None,
                'expected_major':self.expected_major,'allow_write':self.allow_write,'timeout':self.timeout,
                'native_launch':self.native_launch}
