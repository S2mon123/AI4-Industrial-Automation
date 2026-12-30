"""Classify actual selected V17 database configuration without exposing credentials."""
import configparser
from pathlib import Path
from .discovery import selected

def capabilities(cfg):
    installation=selected(cfg);ini=cfg.executable.parent/'PCSCAD.INI';raw=ini.read_bytes();parser=configparser.ConfigParser(interpolation=None,strict=False);parser.read_string(raw.decode('utf16' if raw[:2] in (b'\xff\xfe',b'\xfe\xff') else 'utf-8-sig'))
    section=parser['Database'] if parser.has_section('Database') else {};name=section.get('DatabaseFile','');remote=name.startswith(('\\\\','//'));file=Path(name)
    resolved=file if file.is_absolute() else cfg.executable.parent/'DATABASE'/file
    internal=not remote and (cfg.executable.parent/'DATABASE').resolve() in resolved.resolve().parents
    local_mdb=internal and file.suffix.lower()=='.mdb'
    return {'installation_version':installation['version'],'configured_database_kind':'network-file' if remote else 'local-installation-MDB' if local_mdb else 'external-or-unsupported-database','configured_table':section.get('DBTable','Components'),'local_snapshot_query_support':'SUPPORTED' if local_mdb else 'BLOCKED','remote_source_configured':remote,'remote_query_validation':'NOT RUN','remote_query_support':'NOT IMPLEMENTED in this candidate; no remote connection or credentials are requested','manufacturer_cloud_library':'NOT IMPLEMENTED','database_credentials_returned':False,'tier':'read-only-selected-V17-configuration-inspection','note':'V17 supports multiple database environments; this candidate validates exact local MDB snapshots only. A working local query does not establish remote/cloud library access.'}
