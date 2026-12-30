"""Bounded V17 documented FILE/PINDATA counting expansion for a primary compact PLC view."""
import hashlib,re
from pathlib import Path
from .config import local_path
from .errors import BridgeError

def repeated_symbols(definitions,pindata):
    """V17 manual pp.985,994: literal symbol#n, one PIN segment per occurrence."""
    symbols=[]
    for definition in definitions.split(';'):
        definition=definition.strip()
        match=re.fullmatch(r'([A-Za-z0-9_.-]+)#(\d+)',definition)
        if match:
            count=int(match[2])
            if not 1<=count<=20:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','Symbol repeat count must be 1-20.')
            symbols.extend([match[1]]*count)
        else:symbols.append(definition)
    if len(symbols)>21:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','Expanded symbol count exceeds 21.')
    return symbols,pindata.split(';')

def read_file(value,root):
    if not value.upper().startswith('FILE='):return value,None
    name=value[5:].strip()
    if not re.fullmatch(r'[A-Za-z0-9_. -]{1,120}',name):raise BridgeError('CATALOG_MACRO_UNSUPPORTED','FILE macro must be a plain database-library filename.')
    file=local_path(root/name,exists=True)
    if file.parent!=root.resolve() or file.stat().st_size>1_000_000:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','Macro file escapes its bounded database library.')
    raw=file.read_bytes();encoding='utf16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
    return raw.decode(encoding),{'path':str(file),'sha256':hashlib.sha256(raw).hexdigest()}

def expand_counts(text):
    def expand(match):
        body=match[1];count=int(match[2])
        if not 1<=count<=128:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','PINDATA repetition exceeds limit.')
        def increment(m,index):
            base=8 if m[1]=='O' else 10
            original=m[2];chunks=original.split('.')
            if original.startswith('.') and original[1:].isdigit():return '.'+str(int(original[1:])+index)
            if len(chunks)>2 or not all(x.isdigit() for x in chunks):raise BridgeError('CATALOG_MACRO_UNSUPPORTED','Unsupported PINDATA counting expression.')
            last=int(chunks[-1],base)+index
            value=format(last,'o') if base==8 else str(last)
            if len(chunks)==2:return chunks[0]+'.'+value
            return value
        result=''.join(re.sub(r'\+\+\((O?)(\.?\d+(?:\.\d+)?)\)',lambda m:increment(m,i),body) for i in range(count))
        if body[-1:] in (',',';') and text[match.end():match.end()+1]==body[-1:]:result=result[:-1]
        return result
    # Relative .0 counters are a literal dot suffix, while O0.0 uses octal address increments.
    text=re.sub(r'\{([^{}]+)\}#(\d+)',expand,text)
    if '{' in text or '++' in text or '--' in text:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','Unsupported counting grammar remains after expansion.')
    return text

def literal_view(pcstype,pindata,root,index=0):
    symbols,symbol_source=read_file(pcstype,root);pins,pin_source=read_file(pindata,root)
    if index not in (0,1):raise BridgeError('CATALOG_MACRO_UNSUPPORTED','Only compact primary and the mandatory literal power view are implemented; alternatives/communication remain unverified.')
    definitions=symbols.split(';');pin_sections=pins.split(';')
    if index>=len(definitions) or index>=len(pin_sections):raise BridgeError('CATALOG_MACRO_UNSUPPORTED','FILE does not contain the requested literal view.')
    match=re.fullmatch(r'([A-Za-z0-9_-]+)(?:§(\d{1,2}))?',definitions[index].strip())
    if not match:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','Requested FILE view is not an explicit ordinary symbol/state.')
    primary=expand_counts(pin_sections[index].replace('\r','').replace('\n',''))
    entries=[]
    for raw in primary.split(','):
        item=raw.strip()
        m=re.fullmatch(r'([^\[\]]*)(?:\[([^\[\]]*)\])?',item)
        if not m:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','Unrecognized primary PINDATA port.')
        details=(m[2] or '').split('/')
        entries.append({'name':m[1],'function':details[0] if details else '',
                        'io':next((x[2:] for x in details[1:] if x.startswith('I:')),None)})
    if len(entries)>256:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','Primary port count exceeds limit.')
    return match[1],entries,[x for x in (symbol_source,pin_source) if x],symbols,int(match[2]) if match[2] else None

def primary_view(pcstype,pindata,root):
    name,pins,sources,definitions,state=literal_view(pcstype,pindata,root,0)
    return name,pins,sources,definitions
