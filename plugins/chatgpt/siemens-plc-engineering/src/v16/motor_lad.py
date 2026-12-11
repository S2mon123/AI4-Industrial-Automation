"""Generate two interlocked seal-in LAD networks from a native OB1 export."""
from __future__ import annotations
import copy,itertools,json
from pathlib import Path
import xml.etree.ElementTree as ET

NS='http://www.siemens.com/automation/Openness/SW/NetworkSource/FlgNet/v4'
def local(tag):return tag.rsplit('}',1)[-1]
def child(parent,name):return next((n for n in parent if local(n.tag)==name),None)

def network(run,opposite,start,other_start,base):
    root=ET.Element('{'+NS+'}FlgNet');parts=ET.SubElement(root,'{'+NS+'}Parts');wires=ET.SubElement(root,'{'+NS+'}Wires')
    uid=base
    def fresh():
        nonlocal uid
        uid+=1;return str(uid)
    def contact(name,negated=False,coil=False):
        access=fresh();a=ET.SubElement(parts,'{'+NS+'}Access',{'Scope':'GlobalVariable','UId':access})
        ET.SubElement(ET.SubElement(a,'{'+NS+'}Symbol'),'{'+NS+'}Component',{'Name':name})
        part=fresh();p=ET.SubElement(parts,'{'+NS+'}Part',{'Name':'Coil' if coil else 'Contact','UId':part})
        if negated:ET.SubElement(p,'{'+NS+'}Negated',{'Name':'operand'})
        wire([('IdentCon',{'UId':access}),('NameCon',{'UId':part,'Name':'operand'})])
        return part
    def wire(endpoints):
        w=ET.SubElement(wires,'{'+NS+'}Wire',{'UId':fresh()})
        for kind,attributes in endpoints:ET.SubElement(w,'{'+NS+'}'+kind,attributes)
    def pin(uid,name):return ('NameCon',{'UId':uid,'Name':name})
    stop=contact('Stop_OK');thermal=contact('Overload_OK');interlock=contact(opposite,True)
    hold=contact(run);button=contact(start);conflict=contact(other_start,True);output=contact(run,coil=True)
    merge=fresh();gate=ET.SubElement(parts,'{'+NS+'}Part',{'Name':'O','UId':merge})
    ET.SubElement(gate,'{'+NS+'}TemplateValue',{'Name':'Card','Type':'Cardinality'}).text='2'
    wire([('Powerrail',{}),pin(stop,'in')]);wire([pin(stop,'out'),pin(thermal,'in')]);wire([pin(thermal,'out'),pin(interlock,'in')])
    wire([pin(interlock,'out'),pin(hold,'in'),pin(button,'in')])
    wire([pin(button,'out'),pin(conflict,'in')]);wire([pin(hold,'out'),pin(merge,'in1')])
    wire([pin(conflict,'out'),pin(merge,'in2')]);wire([pin(merge,'out'),pin(output,'in')])
    return root

def generate_from_export(before:Path,after:Path):
    from lxml import etree as L
    # Keep the native interface namespace declarations and prefixes intact.
    # ElementTree rewrites default namespaces to ns0:Member, rejected by V16.
    tree=L.parse(str(before),L.XMLParser(resolve_entities=False,no_network=True));root=tree.getroot();ob=next(n for n in root.iter() if local(n.tag)=='SW.Blocks.OB')
    attributes=child(ob,'AttributeList');language=child(attributes,'ProgrammingLanguage')
    if language is None:language=L.SubElement(attributes,'ProgrammingLanguage')
    language.text='LAD'
    objects=child(ob,'ObjectList')
    if objects is None:objects=L.SubElement(ob,'ObjectList')
    units=[n for n in objects if local(n.tag)=='SW.Blocks.CompileUnit']
    template=copy.deepcopy(units[0]) if units else None
    next_id=max([int(n.get('ID'),16) for n in root.iter() if n.get('ID') is not None]+[0])+16
    for unit in units:objects.remove(unit)
    definitions=[('Forward_Run','Reverse_Run','Forward_Start','Reverse_Start'),
                 ('Reverse_Run','Forward_Run','Reverse_Start','Forward_Start')]
    def native_network(source,parent=None):
        result=L.Element(source.tag,source.attrib,nsmap={None:NS}) if parent is None else L.SubElement(parent,source.tag,source.attrib)
        result.text=source.text
        for n in source:native_network(n,result)
        return result
    for i,definition in enumerate(definitions):
        unit=copy.deepcopy(template) if template is not None else L.Element('SW.Blocks.CompileUnit')
        unit.set('CompositionName','CompileUnits')
        if unit.get('ID') is None:unit.set('ID','0')
        for node in unit.iter():
            if node.get('ID') is not None:node.set('ID',format(next_id,'X'));next_id+=1
        a=child(unit,'AttributeList')
        if a is None:a=L.SubElement(unit,'AttributeList')
        source=child(a,'NetworkSource')
        if source is None:source=L.SubElement(a,'NetworkSource')
        source.clear();source.append(native_network(network(*definition,base=100+i*100)))
        lang=child(a,'ProgrammingLanguage')
        if lang is None:lang=L.SubElement(a,'ProgrammingLanguage')
        lang.text='LAD';objects.append(unit)
    tree.write(str(after),encoding='utf-8',xml_declaration=True,pretty_print=True)
    return after

def evaluate(flg,values):
    parts=child(flg,'Parts');wires=child(flg,'Wires')
    accesses={n.get('UId'):next(x.get('Name') for x in n.iter() if local(x.tag)=='Component')
              for n in parts if local(n.tag)=='Access'}
    instructions={n.get('UId'):n for n in parts if local(n.tag)=='Part'}
    pins={};operands={}
    for wire in wires:
        endpoints=list(wire)
        for e in endpoints:
            if local(e.tag)=='NameCon':pins[e.get('UId'),e.get('Name')]=endpoints
        ident=next((x.get('UId') for x in endpoints if local(x.tag)=='IdentCon'),None)
        if ident is not None:
            for e in endpoints:
                if local(e.tag)=='NameCon' and e.get('Name')=='operand':operands[e.get('UId')]=accesses[ident]
    visiting=set()
    def signal(uid,pin):
        ends=pins[uid,pin]
        if any(local(x.tag)=='Powerrail' for x in ends):return True
        driver=next(x for x in ends if local(x.tag)=='NameCon' and x.get('Name')=='out')
        return output(driver.get('UId'))
    def output(uid):
        if uid in visiting:raise ValueError('Unexpected combinational cycle')
        visiting.add(uid);part=instructions[uid];name=part.get('Name')
        if name=='Contact':
            value=bool(values[operands[uid]])
            if any(local(n.tag)=='Negated' and n.get('Name')=='operand' for n in part):value=not value
            result=signal(uid,'in') and value
        elif name=='O':
            result=any(signal(uid,p) for u,p in pins if u==uid and p.startswith('in'))
        else:raise ValueError('Unsupported part: '+str(name))
        visiting.remove(uid);return result
    coil=next(uid for uid,n in instructions.items() if n.get('Name')=='Coil')
    return operands[coil],signal(coil,'in')

def scan(path,initial):
    values=dict(initial)
    for network_node in ET.parse(path).getroot().iter():
        if local(network_node.tag)=='FlgNet':
            name,result=evaluate(network_node,values);values[name]=result
    return bool(values['Forward_Run']),bool(values['Reverse_Run'])

def verify_roundtrip(expected:Path,actual:Path):
    for path in (expected,actual):
        root=ET.parse(path).getroot()
        networks=[n for n in root.iter() if local(n.tag)=='FlgNet']
        if len(networks)!=2:raise ValueError('Expected exactly two motor LAD networks')
        for node in networks:
            instructions=[n for n in child(node,'Parts') if local(n.tag)=='Part']
            names=[n.get('Name') for n in instructions]
            if names.count('Coil')!=1 or names.count('Contact')!=6 or names.count('O')!=1 or len(names)!=8:
                raise ValueError('Unexpected LAD instruction or extra output')
    cases=0
    for bits in itertools.product([False,True],repeat=6):
        f,r,fs,rs,stop,thermal=bits
        values=dict(zip(('Forward_Run','Reverse_Run','Forward_Start','Reverse_Start','Stop_OK','Overload_OK'),bits))
        forward=stop and thermal and not r and (f or (fs and not rs))
        reverse=stop and thermal and not forward and (r or (rs and not fs))
        if scan(expected,values)!=(forward,reverse) or scan(actual,values)!=(forward,reverse):
            raise ValueError('Motor LAD scan differs from the expected logic: '+repr(values))
        if forward and reverse:raise ValueError('Both directions energized')
        cases+=1
    return {'verified':True,'truth_table_cases':cases,'networks':2,
            'scope':'LAD graph semantics, not PLC runtime or physical motor operation'}

def validate_network_schemas(path:Path,schema_dir:Path):
    from lxml import etree as L
    source=L.parse(str(path));messages=[]
    for flg in source.xpath('//*[local-name()="FlgNet"]'):
        namespace=L.QName(flg).namespace
        schema=L.Element('{http://www.w3.org/2001/XMLSchema}schema',
          nsmap={'xs':'http://www.w3.org/2001/XMLSchema',None:namespace},targetNamespace=namespace,elementFormDefault='qualified')
        L.SubElement(schema,'{http://www.w3.org/2001/XMLSchema}include',schemaLocation=(schema_dir/'SW.PlcBlocks.LADFBD_v4.xsd').resolve().as_uri())
        check=L.XMLSchema(schema);check.assertValid(flg);messages.append('passed')
    return messages
