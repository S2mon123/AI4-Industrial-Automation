"""Bounded V17 literal/alternative PLC FILE views, derived from the actual source files."""
import re
from .catalog_macro import read_file,expand_counts
from .errors import BridgeError

def ports(section):
    result=[]
    for value in section.strip().split(','):
        m=re.fullmatch(r'([^\[\]]*)(?:\[([^\[\]]*)\])?',value.strip())
        if not m:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','Unsupported FILE pin field.')
        fields=(m[2] or '').split('/')
        result.append({'name':m[1],'function':fields[0],'io':next((v[2:] for v in fields[1:] if v.startswith('I:')),None)})
    return result

def parse_views(definitions,pindata):
    """Alternatives consume distinct PIN segments in manufacturer-declared order (V17 pp.988–990)."""
    sections=expand_counts(pindata).replace('\r','').replace('\n','').split(';')
    while sections and not sections[-1].strip():sections.pop()
    views=[];alternatives=[];cursor=0
    def ordinary(value,group=None,choice=None):
        nonlocal cursor
        m=re.fullmatch(r'([A-Za-z0-9_-]+)(?:§(\d{1,2}))?(?:#(\d{1,2}))?',value.strip())
        if not m:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','FILE view is not a bounded literal symbol/state/repeat.')
        count=int(m[3] or 1)
        if not 1<=count<=64:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','FILE symbol repetition limit exceeded.')
        indices=[]
        for occurrence in range(count):
            if cursor>=len(sections):raise BridgeError('CATALOG_MACRO_UNSUPPORTED','FILE symbol/PIN section count differs.')
            index=len(views);views.append({'index':index,'symbol':m[1],'definition':value.strip(),'state':int(m[2]) if m[2] else None,
                'occurrence':occurrence,'pin_metadata':ports(sections[cursor]),'alternative_group':group,'alternative_choice':choice})
            indices.append(index);cursor+=1
        return indices
    for definition in definitions.replace('\r','').replace('\n','').split(';'):
        definition=definition.strip()
        if not definition:continue
        if definition.startswith('[') and definition.endswith(']'):
            group=len(alternatives);choices=[ordinary(v,group,i) for i,v in enumerate(definition[1:-1].split('|'))]
            alternatives.append({'id':group,'choices':choices})
        else:ordinary(definition)
    if cursor!=len(sections) or len(views)>64:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','FILE views/PIN data not completely accounted for.')
    return views,alternatives

def load(pcstype,pindata,root):
    definitions,ds=read_file(pcstype,root);pin_source,ps=read_file(pindata,root)
    views,alternatives=parse_views(definitions,pin_source)
    return views,alternatives,[v for v in (ds,ps) if v],definitions
