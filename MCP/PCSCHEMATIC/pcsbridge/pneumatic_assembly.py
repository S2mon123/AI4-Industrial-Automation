"""Source-bound native V17 5/2 monostable symbol composition.

Edits only a libtype in the new, owned document. Vendor SYM files are immutable.
The original five-port core is retained; its two pressure-pilot operators are
replaced with the shipped spring/electromagnet glyphs through native line APIs.
"""
import hashlib,json
from .errors import BridgeError
from .native import items,invoke_out

PROFILE='v17-stock-monostable-52-v1'
HASHES={'body':'dcfecd5156fc795107d6c52e57c96c554061f6ba8da5029c1a88d3c4ce81b14c','spring':'fe33600ddf63ec39f430a017620fa0117b69f01e2a0e3487599759455ad89521','solenoid':'2cb880c12a4f87956f4c759d6940bc62f5001dd414758680487bca6ef050a5c4'}
PORTS=[('1',[-7500,7500,0],'2','A'),('2',[-7500,-7500,0],'3','R'),('3',[-5000,-7500,0],'1','P'),('4',[-2500,7500,0],'4','B'),('5',[-2500,-7500,0],'5','S'),('6',[-15000,0,0],None,None),('7',[15000,0,0],None,None)]
STYLE=('IsElectrical','LineStyle','Color','PenWidth','IsFilled','IsJumperingLink','Pattern','MultilineDistance','IsCurvedLine','Visible','State')

def line_signature(line):
    return {'points':[list(invoke_out(p,'GetPosition',[3]*3)) for p in items(line.Points,100)],'point_status':[int(p.LStatus) for p in items(line.Points,100)],'style':{k:getattr(line,k) for k in STYLE}}

def signature(lib):
    return {'lines':[line_signature(line) for line in items(lib.Lines,200)],'ports':[{'name':str(c.PinName),'function':str(c.ConnectionTexts.FunctionText.Value),'function_visible':bool(c.ConnectionTexts.FunctionText.Visible),'position':list(invoke_out(c,'GetPosition',[3]*3)),'conducting':bool(c.IsElectrical)} for c in items(lib.Connections,20)]}

def compose(adapter,doc,body,operators):
    if any(str(t.Name)=='EngiAxis_V17_Monostable52' for t in items(doc.Drawing.LibTypes,5000)):raise BridgeError('CAPABILITY_BLOCKED','This document already contains the composed native profile; implicit replacement/recomposition is refused.')
    for role,path in {'body':body,**operators}.items():
        if hashlib.sha256(path.read_bytes()).hexdigest()!=HASHES[role]:raise BridgeError('CAPABILITY_BLOCKED','Unreviewed source for the V17 monostable 5/2 profile.',details={'role':role})
    lib=adapter._load_library(doc,body)
    if bool(lib.IsUsed):raise BridgeError('CAPABILITY_BLOCKED','The source valve libtype is already used elsewhere in this document; in-document composition is refused.')
    before=signature(lib)
    observed=[(str(c.PinName),list(invoke_out(c,'GetPosition',[3]*3))) for c in items(lib.Connections,20)]
    if observed!=[(n,p) for n,p,_,_ in PORTS] or int(lib.Arcs.Count)!=0:raise BridgeError('PIN_MAP_MISMATCH','Actual native 5/2 source geometry differs from the versioned profile.')
    # Preserve the complete core, including the original arrow polygons/styles.
    removed=[]
    for line in items(lib.Lines,200):
        row=line_signature(line)
        if any(abs(p[0])>10000 for p in row['points']):removed.append(row);line.Delete()
    for con,(old,position,new,role) in zip(items(lib.Connections,20),PORTS):
        if new is None:con.Delete()
        else:
            con.PinName=new;con.ConnectionTexts.FunctionText.Value=role
            # Port role remains native metadata. The existing profile has tight
            # shared text anchors; use the explicit page port numbers for display.
            con.ConnectionTexts.FunctionText.Visible=False
    copies=[]
    for role,mirror,dx in [('spring',False,-7500),('solenoid',True,7500)]:
        operator=adapter._load_library(doc,operators[role])
        if int(operator.Connections.Count)!=0 or int(operator.Arcs.Count)!=0:raise BridgeError('CAPABILITY_BLOCKED','Reviewed actuator glyph must have no fluid ports/arcs.')
        for source in items(operator.Lines,100):
            expected=line_signature(source);expected['points']=[[(-x if mirror else x)+dx,y,z] for x,y,z in expected['points']]
            dest=lib.Lines.Add()
            for key,value in expected['style'].items():setattr(dest,key,value)
            for point,status in zip(expected['points'],expected['point_status']):
                dest.AddPointXYZ(*point);dest.Points.Item(int(dest.Points.Count)-1).LStatus=status
            if line_signature(dest)!=expected:raise BridgeError('READBACK_MISMATCH','Native actuator glyph copy changed its geometry/style.')
            copies.append({'role':role,'geometry':expected})
    lib.Name='EngiAxis_V17_Monostable52';lib.Title='Generic single-solenoid mechanical-spring-return 5/2'
    expected=signature(lib)
    if len(expected['ports'])!=5 or {p['name'] for p in expected['ports']}!={'1','2','3','4','5'}:raise BridgeError('READBACK_MISMATCH','Assembled valve must have exactly five work/supply/exhaust ports and no pressure-pilot ports.')
    core_before=[row for row in before['lines'] if all(abs(p[0])<=10000 for p in row['points'])]
    if expected['lines'][:len(core_before)]!=core_before:raise BridgeError('READBACK_MISMATCH','Native five-port core geometry/style changed during composition.')
    return lib,{'profile':PROFILE,'source_sha256':HASHES,'removed_pressure_pilot_lines':len(removed),'copied_native_operator_lines':len(copies),'native_signature':expected,'normal_position':'left cell adjacent to spring; pressure 1->2, 4->5','energized_position':'right cell adjacent to one solenoid; pressure 1->4, 2->3','port_designation_source':'Festo TYP04_EN.PDF 2011/05 p15: supply1, working2/4, exhaust3/5. This is a generic teaching composition, not selection of a Festo product.','flow_state_scope':'Engineering intent matching native glyphs, not a native fluid simulation or commissioned valve.'}
