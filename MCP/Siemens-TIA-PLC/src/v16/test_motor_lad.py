import importlib.util,tempfile,unittest
from pathlib import Path
from motor_lad import generate_from_export,verify_roundtrip,scan

BASE='<Document><Engineering version="V16"/><SW.Blocks.OB ID="0"><AttributeList><Name>Main</Name><Number>1</Number><ProgrammingLanguage>FBD</ProgrammingLanguage></AttributeList><ObjectList/></SW.Blocks.OB></Document>'

class MotorLad(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        before=self.root/'before.xml';before.write_text(BASE);self.path=self.root/'motor.xml'
        generate_from_export(before,self.path)
    def tearDown(self):self.temp.cleanup()
    def test_all_64_input_and_state_cases(self):
        self.assertEqual(verify_roundtrip(self.path,self.path)['truth_table_cases'],64)
    def test_seal_in_and_stop_dominance(self):
        v=dict(Forward_Run=True,Reverse_Run=False,Forward_Start=False,Reverse_Start=False,Stop_OK=True,Overload_OK=True)
        self.assertEqual(scan(self.path,v),(True,False))
        v['Stop_OK']=False;self.assertEqual(scan(self.path,v),(False,False))
    def test_opposite_start_does_not_reverse_running_motor(self):
        v=dict(Forward_Run=True,Reverse_Run=False,Forward_Start=False,Reverse_Start=True,Stop_OK=True,Overload_OK=True)
        self.assertEqual(scan(self.path,v),(True,False))
    def test_simultaneous_start_is_blocked_from_idle(self):
        v=dict(Forward_Run=False,Reverse_Run=False,Forward_Start=True,Reverse_Start=True,Stop_OK=True,Overload_OK=True)
        self.assertEqual(scan(self.path,v),(False,False))
    def test_native_interface_namespace_prefix_is_preserved(self):
        # V16 rejected ns0:Member even though its namespace URI was correct.
        from lxml import etree as L
        text=BASE.replace('<Name>Main</Name>',
          '<Interface><Sections xmlns="http://www.siemens.com/automation/Openness/SW/Interface/v4">'
          '<Section Name="Input"><Member Name="Initial_Call" Datatype="Bool"/></Section>'
          '</Sections></Interface><Name>Main</Name>')
        before=self.root/'native_interface.xml';before.write_text(text)
        after=self.root/'native_interface_after.xml';generate_from_export(before,after)
        members=L.parse(str(after)).xpath('//*[local-name()="Member"]')
        self.assertEqual(len(members),1)
        self.assertIsNone(members[0].prefix)
        self.assertEqual(members[0].get('Name'),'Initial_Call')
    def test_extra_network_is_rejected(self):
        from lxml import etree as L
        import copy
        tree=L.parse(str(self.path));unit=tree.xpath('//*[local-name()="SW.Blocks.CompileUnit"]')[0]
        unit.getparent().append(copy.deepcopy(unit));tree.write(str(self.path))
        with self.assertRaisesRegex(ValueError,'exactly two'):verify_roundtrip(self.path,self.path)
    def test_changed_coil_is_rejected(self):
        text=self.path.read_text(encoding='utf-8').replace('Name="Forward_Run"','Name="Reverse_Run"')
        wrong=self.root/'wrong.xml';wrong.write_text(text,encoding='utf-8')
        with self.assertRaises(ValueError):verify_roundtrip(self.path,wrong)

if __name__=='__main__':unittest.main()
