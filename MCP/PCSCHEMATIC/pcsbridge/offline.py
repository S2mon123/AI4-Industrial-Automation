"""Bounded text-PRO inspection. This is not a native electrical netlist."""
import collections
import hashlib
import importlib.util
import math
import re
from pathlib import Path
from .errors import BridgeError

TOKEN=re.compile(r'''"[^"\r\n]*"|'[^'\r\n]*'|[^\s"']+''')
LIMIT=24_000_000
# Graphics implemented by the preserved 0.1.0 walker. Other records remain visible as raw data.
GRAPHICS={'.polyline','.Point','.arc','.Text','.com','.Pagehead','.Name','.Typ','.PinName','.SignalRef','.Lname','.SingleRef'}
METADATA={'.Title','.end','.con','.RefId','.Art','.Func','.PinLab','.PinDes','.PinFunc',
          '.PCsCADProject','.PCsCADSymbol','.PageNo','.xyz','.Born','.Comment'}
MINIMUM={'.PCsCADSymbol':2,'.PageNo':2,'.Title':2,'.com':14,'.Pagehead':14,
         '.polyline':9,'.Point':4,'.arc':14,'.Text':12,'.con':4}

def decode(raw):
    if len(raw)>LIMIT:raise BridgeError('RESOURCE_LIMIT','PRO exceeds 24 MB.')
    try:
        return raw.decode('utf-16' if raw[:2] in (b'\xff\xfe',b'\xfe\xff') else 'utf-8-sig')
    except UnicodeError as e:
        raise BridgeError('ENCODING_UNSUPPORTED','Expected Unicode text PRO; binary/compressed PRO needs the native interface.') from e

def parse(raw):
    text=decode(raw);lines=text.splitlines()
    if len(lines)>300_000:raise BridgeError('RESOURCE_LIMIT','Record count exceeds limit.')
    if not lines or not re.match(r'^\.PCsCADProject\s',lines[0]):
        raise BridgeError('FORMAT_UNSUPPORTED','Expected a text PCSCHEMATIC PRO project.')
    match=re.search(r'\bV(\d+)\.(\d+)\b',lines[0])
    if not match or not 11<=int(match[1])<=20:
        raise BridgeError('FORMAT_UNSUPPORTED','Text parser supports observed legacy V11-V20 headers only.')
    defs={};pages=[];group=None;unknown=[];allrecords=[]
    for number,line in enumerate(lines,1):
        if len(line)>16384:raise BridgeError('RESOURCE_LIMIT','Record exceeds 16 KiB.',details={'line':number})
        if not line.startswith('.'):continue
        matches=list(TOKEN.finditer(line))
        # A tokenizer must cover every non-whitespace source byte; unmatched quotes are errors.
        cursor=0;a=[]
        for m in matches:
            if line[cursor:m.start()].strip():raise BridgeError('MALFORMED_RECORD','Unmatched quoting.',details={'line':number})
            v=m.group();a.append(v[1:-1] if v[:1] in ('"',"'") else v);cursor=m.end()
        if line[cursor:].strip() or not a:raise BridgeError('MALFORMED_RECORD','Unmatched quoting.',details={'line':number})
        tag=a[0]
        if len(a)<MINIMUM.get(tag,1):
            raise BridgeError('MALFORMED_RECORD','Record has too few fields.',details={'line':number,'tag':tag,'fields':len(a)})
        text_payload_tags={'.Art','.Typ','.Name','.Func','.PinName','.PinFunc','.PinLab','.PinDes','.Text','.Field','.Title','.SignalRef','.SingleRef'}
        for index,token in enumerate(a[1:],1):
            # Catalog article/pin/name values are identifiers, even when they
            # contain only digits (e.g. a 13-digit EAN). Geometry bounds still
            # apply to every numeric coordinate/style field after that value.
            if index==1 and tag in text_payload_tags:continue
            if re.fullmatch(r'[+-]?(?:nan|inf(?:inity)?)',token,re.I):
                raise BridgeError('INVALID_NUMBER','Non-finite number.',details={'line':number})
            if re.fullmatch(r'[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?',token):
                value=float(token)
                if not math.isfinite(value) or abs(value)>1e12:
                    raise BridgeError('INVALID_NUMBER','Number exceeds safe range.',details={'line':number})
        if tag=='.arc' and float(a[7])<0:raise BridgeError('INVALID_NUMBER','Negative radius.',details={'line':number})
        allrecords.append((number,a))
        if tag not in GRAPHICS|METADATA:unknown.append({'line':number,'tag':tag,'fields':a[1:]})
        if tag=='.PCsCADSymbol':
            group=[];key=Path(a[1].replace('\\','/')).name.casefold()
            defs.setdefault(key,[]).append((a[1].casefold(),group))
        elif tag=='.PageNo':
            group=[];pages.append({'number':a[1],'title':'','records':group,'header':a})
        elif group is not None:
            if tag=='.Title' and pages:pages[-1]['title']=a[1]
            group.append((number,a))
    if not 1<=len(pages)<=250:raise BridgeError('RESOURCE_LIMIT','Expected 1-250 pages.')
    return {'sha256':hashlib.sha256(raw).hexdigest(),'header_version':match[0],
            'defs':defs,'pages':pages,'allrecords':allrecords,'unknown':unknown}

def coverage(project):
    counts=collections.Counter(a[0] for _,a in project['allrecords'])
    total=sum(counts.values());unknown=project['unknown']
    return {'status':'PARTIAL' if unknown else 'RECOGNIZED_RECORDS',
            'total_records':total,'unknown_records':len(unknown),
            'recognized_ratio':(total-len(unknown))/total if total else 0,
            'unknown':unknown[:200],'unknown_truncated':len(unknown)>200,
            'native_semantics_verified':False,
            'limitations':['Raw records are preserved; record recognition does not establish electrical connectivity.',
                           'Text-PRO syntax is based on observed files, not a vendor file-format SDK.']}

def summary(project):
    return {'sha256':project['sha256'],'header_version':project['header_version'],
            'symbol_definitions':sum(map(len,project['defs'].values())),
            'pages':[{'page':i,'number':p['number'],'title':p['title'],
                      'counts':dict(collections.Counter(a[0] for _,a in p['records']))}
                     for i,p in enumerate(project['pages'],1)],'coverage':coverage(project),'tier':'offline-text-parse'}

def primitives(project,index):
    if type(index) is not int or not 1<=index<=len(project['pages']):raise BridgeError('INVALID_ARGUMENT','Page is one-based and outside range.')
    records=project['pages'][index-1]['records'];style=None
    for line,a in records:
        if a[0]=='.polyline':style=a
        if a[0]=='.Point' and style is None:
            raise BridgeError('MALFORMED_RECORD','Point has no polyline.',details={'line':line})
    path=Path(__file__).resolve().parents[1]/'legacy'/'0.1.0'/'project.py'
    spec=importlib.util.spec_from_file_location('_pcs_legacy_walker',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    try:result=module.strokes(project,index)
    except (ValueError,IndexError,KeyError,UnboundLocalError,OverflowError) as e:
        raise BridgeError('PARSE_INCOMPLETE','Legacy graphics walker cannot safely interpret these records.',details={'reason':str(e)}) from e
    result['coverage']=coverage(project)
    result['coverage']['status']='PARTIAL' if result['instances'] or result['issues'] or project['unknown'] else 'GRAPHICS_ONLY'
    if result['instances']:
        result['issues'].append({'code':'TRANSFORM_INFERRED','message':'Legacy placement mirror/rotation matching is heuristic; native readback is required.'})
    result['tier']='offline-graphics-approximation'
    return result
