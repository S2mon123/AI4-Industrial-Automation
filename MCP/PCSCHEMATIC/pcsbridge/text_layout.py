"""Display-only name-text geometry; values and electrical object properties are excluded."""
import math
from .errors import BridgeError

def validate(value):
    if not isinstance(value,dict) or not value or set(value)-{'x_mm','y_mm','rotation','height_mm','origin'}:
        raise BridgeError('INVALID_PLAN','name_text accepts only display position, rotation and height; its text value cannot be changed.')
    if ('x_mm' in value)!=('y_mm' in value):raise BridgeError('INVALID_PLAN','Name text coordinates require both x_mm and y_mm.')
    for key in ('x_mm','y_mm','height_mm'):
        if key in value and (type(value[key]) not in (int,float) or not math.isfinite(value[key]) or abs(value[key])>10000):raise BridgeError('INVALID_PLAN','Name text coordinates/height must be finite.')
    if 'height_mm' in value and not 1<=value['height_mm']<=20:raise BridgeError('INVALID_PLAN','Name text height must be 1-20 mm.')
    if 'rotation' in value and (type(value['rotation']) is not int or not 0<=value['rotation']<3600):raise BridgeError('INVALID_PLAN','Name text rotation is integer tenths of a degree.')
    if 'origin' in value and (type(value['origin']) is not int or not 0<=value['origin']<=8):raise BridgeError('INVALID_PLAN','Text origin must be the native V17 alignment enum 0-8.')

def apply(text,layout):
    validate(layout)
    if 'x_mm' in layout:text.SetPosition(round(layout['x_mm']*1000),round(layout['y_mm']*1000),0)
    if 'rotation' in layout:text.Rotation=layout['rotation']
    if 'origin' in layout:text.Origin=layout['origin']
    if 'height_mm' in layout:
        font=text.Font;name=str(font.Name);font.Height=round(layout['height_mm']*10);font.Name=name

def matches(layout,actual):
    if 'x_mm' in layout and actual['position_mm']!=[round(layout['x_mm']*1000)/1000,round(layout['y_mm']*1000)/1000,0]:return False
    if 'rotation' in layout and actual['rotation']!=layout['rotation']:return False
    if 'height_mm' in layout and actual['height_mm']!=round(layout['height_mm']*10)/10:return False
    if 'origin' in layout and actual.get('origin')!=layout['origin']:return False
    return True

def verify_scope(before,after,edits):
    def inventory(snapshot):
        return {(i,s['name'],tuple(s['position_mm'])):{'name_text':s['name_text_layout'],'reference_text':s.get('reference_text_layout')} for i,p in enumerate(snapshot['pages'],1) for s in p['symbols']}
    a=inventory(before);b=inventory(after)
    if set(a)!=set(b):raise BridgeError('UNINTENDED_DISPLAY_CHANGE','Display-only editing changed the native object set or geometry.')
    requested={(e['page'],e['symbol']):{field:e[field] for field in ('name_text','reference_text') if field in e} for e in edits}
    for key,original in a.items():
        for slot,original_text in original.items():
            actual_text=b[key][slot];layout=requested.get(key[:2],{}).get(slot,{});allowed=set()
            if original_text is None:
                if actual_text is not None:raise BridgeError('UNINTENDED_DISPLAY_CHANGE','An undeclared reference text was created.')
                continue
            if actual_text is None:raise BridgeError('UNINTENDED_DISPLAY_CHANGE','An existing reference text disappeared.')
            if 'x_mm' in layout:allowed.add('position_mm')
            if 'rotation' in layout:allowed.add('rotation')
            if 'height_mm' in layout:allowed.add('height_mm')
            if 'origin' in layout:allowed.add('origin')
            for field,value in original_text.items():
                if field not in allowed and actual_text.get(field)!=value:
                    raise BridgeError('UNINTENDED_DISPLAY_CHANGE','An unrequested text property changed.',details={'page':key[0],'symbol':key[1],'slot':slot,'property':field})
    return True
