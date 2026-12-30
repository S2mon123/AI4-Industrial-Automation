"""Declare actual header datafield names before LoadPageHeader can prompt.

Only FirstProjData/FirstPageData/FirstSymbolData names are added, with empty
values. Existing names/values are never replaced and vendor bytes are untouched.
"""
from .symbol_text import records
from .errors import BridgeError

SCOPES={10:'ProjectDataDefs',20:'PageDataDefs',300:'SymbolDataDefs'}

def required(raw):
    rows,_=records(raw);result={scope:[] for scope in SCOPES.values()};name=None
    for row in rows:
        if row[0]=='.Field':name=row[1] if len(row)>1 else None
        elif row[0]=='.Fdata':
            if name is not None:
                if len(row)<3:raise BridgeError('SYMBOL_FORMAT_UNSUPPORTED','Truncated header field binding.')
                try:code=int(row[2])
                except ValueError as e:raise BridgeError('SYMBOL_FORMAT_UNSUPPORTED','Invalid native field binding number.') from e
                scope=SCOPES.get(code)
                if scope:
                    if not name.strip() or len(name)>160:raise BridgeError('SYMBOL_FORMAT_UNSUPPORTED','Header custom datafield name is empty or too long.')
                    if name not in result[scope]:result[scope].append(name)
            name=None
    return result

def ensure(drawing,path):
    result={}
    for scope,names in required(path.read_bytes()).items():
        existing=list(getattr(drawing,scope) or ());add=[name for name in names if name not in existing]
        if add:
            setattr(drawing,scope,tuple(existing+add))
            if list(getattr(drawing,scope))!=existing+add:raise BridgeError('READBACK_MISMATCH','Native header definitions did not preserve their original order.')
        result[scope]={'existing':existing,'added_empty':add}
    return result
