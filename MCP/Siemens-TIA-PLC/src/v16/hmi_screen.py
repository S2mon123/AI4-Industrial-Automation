"""Generate the native-tested V16 internal-tag button fixture; no IO dynamization."""
from pathlib import Path
from lxml import etree as E
import argparse

def generate(path):
    root=E.Element('Document');E.SubElement(root,'Engineering',version='V16');counter=0
    def obj(parent,kind,composition,attributes):
        nonlocal counter
        n=E.SubElement(parent,kind,ID=format(counter,'X'),CompositionName=composition);counter+=1
        a=E.SubElement(n,'AttributeList')
        for k,v in attributes.items():E.SubElement(a,k).text=str(v)
        return n
    def objects(n):
        x=n.find('ObjectList')
        return x if x is not None else E.SubElement(n,'ObjectList')
    def text(n,composition,value):
        mt=obj(objects(n),'MultilingualText',composition,{})
        item=obj(objects(mt),'MultilingualTextItem','Items',{'Culture':'zh-CN'})
        # WinCC text is rich-text markup, not literal HTML source text.
        t=E.SubElement(item.find('AttributeList'),'Text');body=E.SubElement(t,'body');E.SubElement(body,'p').text=value
    def event(button,event_name,function,tag):
        ev=obj(objects(button),'Hmi.Event.Event','Events',{'Name':event_name})
        handler=obj(objects(ev),'Hmi.Event.FunctionListEventHandler','EventHandler',{})
        entry=obj(objects(handler),'Hmi.Event.FunctionListEntry','FunctionListEntries',{'Name':function,'Type':'SystemFunction'})
        p=obj(objects(entry),'Hmi.Event.FunctionListEntryParameter','Parameters',{'Name':'Tag'})
        link=E.SubElement(E.SubElement(p,'LinkList'),'Value',TargetID='@OpenLink');E.SubElement(link,'Name').text=tag
    screen=obj(root,'Hmi.Screen.Screen','Screens',{'Name':'Motor_Control','Number':1,'Width':800,'Height':480})
    layer=obj(objects(screen),'Hmi.Screen.ScreenLayer','Layers',{'Name':'Motor demo','Index':0})
    items=objects(layer)
    def control(kind,name,x,y,w,h):
        return obj(items,'Hmi.Screen.'+kind,'ScreenItems',{'ObjectName':name,'Left':x,'Top':y,'Width':w,'Height':h})
    text(control('TextField','Title',24,20,752,48),'Text','电机控制 · HMI 内部变量测试')
    text(control('TextField','Instructions',24,76,752,48),'Text','内部变量按钮测试：按下写入 1，松开恢复 0。')
    for i,(name,label,tag) in enumerate([('Forward','正转请求','Forward_Request'),('Reverse','反转请求','Reverse_Request'),('Stop','停止请求','Stop_Request')]):
        x=32+i*252
        b=control('Button','Btn_'+name,x,154,232,92)
        text(b,'TextOff',label);text(b,'TextOn',label)
        event(b,'Press','SetBit',tag);event(b,'Release','ResetBit',tag)
        text(control('TextField','Label_'+name,x,270,232,48),'Text','按下 = 1，松开 = 0')
    text(control('TextField','Scope',24,414,752,42),'Text','独立界面测试：使用 HMI 内部变量，未连接 PLC 或电机。')
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    E.ElementTree(root).write(str(path),encoding='utf-8',xml_declaration=True,pretty_print=True)
    return path

def generate_tags(path):
    root=E.Element('Document');E.SubElement(root,'Engineering',version='V16')
    table=E.SubElement(root,'Hmi.Tag.TagTable',ID='0',CompositionName='TagTables')
    E.SubElement(E.SubElement(table,'AttributeList'),'Name').text='Motor_Internal'
    ol=E.SubElement(table,'ObjectList')
    for i,name in enumerate(('Forward_Request','Reverse_Request','Stop_Request'),1):
        tag=E.SubElement(ol,'Hmi.Tag.Tag',ID=format(i,'X'),CompositionName='Tags')
        attrs=E.SubElement(tag,'AttributeList');E.SubElement(attrs,'Name').text=name;E.SubElement(attrs,'Length').text='1'
        links=E.SubElement(tag,'LinkList')
        for kind in ('DataType','HmiDataType'):
            E.SubElement(E.SubElement(links,kind,TargetID='@OpenLink'),'Name').text='Bool'
    E.ElementTree(root).write(str(path),encoding='utf-8',xml_declaration=True,pretty_print=True)
    return Path(path)

def verify_internal_buttons(screen,tag_table):
    parser=E.XMLParser(resolve_entities=False,no_network=True)
    s=E.parse(str(screen),parser);t=E.parse(str(tag_table),parser)
    expected={'Btn_Forward':'Forward_Request','Btn_Reverse':'Reverse_Request','Btn_Stop':'Stop_Request'}
    tags={n.findtext('AttributeList/Name'):n for n in t.xpath('//Hmi.Tag.Tag')}
    if set(tags)!=set(expected.values()):raise ValueError('Unexpected internal-tag contract')
    for n in tags.values():
        if n.findtext('LinkList/DataType/Name')!='Bool' or n.find('LinkList/Connection') is not None:
            raise ValueError('Fixture tags must be internal Bool tags')
    buttons=s.xpath('//Hmi.Screen.Button')
    if len(buttons)!=3:raise ValueError('Expected three buttons')
    for b in buttons:
        name=b.findtext('AttributeList/ObjectName')
        if name not in expected:raise ValueError('Unexpected button')
        events={e.findtext('AttributeList/Name'):e for e in b.xpath('./ObjectList/Hmi.Event.Event')}
        for event,fn in [('Press','SetBit'),('Release','ResetBit')]:
            if event not in events:raise ValueError('Missing '+event+' event')
            entries=events[event].xpath('.//Hmi.Event.FunctionListEntry')
            if len(entries)!=1 or entries[0].findtext('AttributeList/Name')!=fn:raise ValueError('Unexpected button function')
            names=entries[0].xpath('.//Hmi.Event.FunctionListEntryParameter[AttributeList/Name="Tag"]/LinkList/Value/Name/text()')
            if names!=[expected[name]]:raise ValueError('Button tag mismatch')
    if s.xpath('//Hmi.Screen.IOField'):raise ValueError('Unverified IO fields are outside this fixture')
    ids=s.xpath('//@ID')
    if len(set(ids))!=len(ids):raise ValueError('Duplicate object IDs')
    return {'verified':True,'buttons':3,'paired_events':6,'internal_bool_tags':3,'runtime_verified':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);print(generate(p.parse_args().output))
