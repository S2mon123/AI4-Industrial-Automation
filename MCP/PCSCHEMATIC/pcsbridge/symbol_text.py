"""Read bounded V17 text symbols without weakening the Unicode PRO decoder."""
import hashlib,math,re
from .errors import BridgeError
from .offline import TOKEN

def decode_symbol(raw):
    if len(raw)>4_000_000:raise BridgeError('RESOURCE_LIMIT','Symbol text exceeds 4 MB.')
    encodings=['utf16'] if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else ['utf-8-sig','cp1252']
    text=None
    for encoding in encodings:
        try:text=raw.decode(encoding);break
        except UnicodeError:continue
    if text is None or any(ord(c)<32 and c not in '\t\r\n' for c in text):
        raise BridgeError('SYMBOL_ENCODING_UNSUPPORTED','Expected a bounded UTF-8, BOM UTF-16 or legacy Windows-1252 text SYM; binary data is refused.')
    lines=text.splitlines()
    if not lines or not re.match(r'^\.PCsCADSymbol\s',lines[0]):raise BridgeError('SYMBOL_FORMAT_UNSUPPORTED','Expected a text PCSCHEMATIC symbol header.')
    if len(lines)>100_000 or any(len(line)>16384 for line in lines):raise BridgeError('RESOURCE_LIMIT','Symbol record limit exceeded.')
    return text,{'encoding':encoding,'sha256':hashlib.sha256(raw).hexdigest(),'tier':'bounded-symbol-text-read; native load and electrical behavior unverified'}

def records(raw):
    text,evidence=decode_symbol(raw)
    result=[]
    for number,line in enumerate(text.splitlines(),1):
        if not line.startswith('.'):continue
        matches=list(TOKEN.finditer(line));cursor=0;fields=[]
        for m in matches:
            if line[cursor:m.start()].strip():raise BridgeError('SYMBOL_FORMAT_UNSUPPORTED','Unmatched quote in symbol record.',details={'line':number})
            v=m.group();fields.append(v[1:-1] if v[:1] in ('"',"'") else v);cursor=m.end()
        if line[cursor:].strip():raise BridgeError('SYMBOL_FORMAT_UNSUPPORTED','Unmatched quote in symbol record.',details={'line':number})
        if fields:result.append(fields)
    return result,evidence

def geometry(raw):
    rows,evidence=records(raw);points=[];pins=[]
    def finite(value):
        number=float(value)
        if not math.isfinite(number) or abs(number)>10_000_000:raise BridgeError('SYMBOL_GEOMETRY_UNSUPPORTED','Symbol coordinate is nonfinite or outside the 10000 mm profile.')
        return number/1000
    for row in rows:
        if row[0] in ('.Point','.con') and len(row)>=4:
            p=[finite(row[2]),finite(row[3])];points.append(p)
            if row[0]=='.con':pins.append(p)
        elif row[0]=='.arc' and len(row)>=10:
            x,y,r=finite(row[2]),finite(row[3]),abs(finite(row[7]));points.extend([[x-r,y-r],[x+r,y+r]])
    bounds=[min(p[0] for p in points),min(p[1] for p in points),max(p[0] for p in points),max(p[1] for p in points)] if points else None
    return {'bounds_mm':bounds,'pin_positions_mm':pins,'evidence':evidence,'scope':'Conservative text-SYM point/connection and full arc-circle envelope; excludes font extents, state visibility and native rendering.'}
