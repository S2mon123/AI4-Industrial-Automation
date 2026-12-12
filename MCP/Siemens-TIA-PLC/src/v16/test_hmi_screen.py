import tempfile,unittest
from pathlib import Path
from lxml import etree as E
from hmi_screen import generate,generate_tags,verify_internal_buttons

class HmiFixture(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();root=Path(self.temp.name)
        self.screen=generate(root/'screen.xml');self.tags=generate_tags(root/'tags.xml')
    def tearDown(self):self.temp.cleanup()
    def test_button_contract(self):
        self.assertEqual(verify_internal_buttons(self.screen,self.tags)['paired_events'],6)
    def test_missing_release_is_rejected(self):
        tree=E.parse(str(self.screen));event=tree.xpath('//Hmi.Event.Event[AttributeList/Name="Release"]')[0]
        event.getparent().remove(event);tree.write(str(self.screen))
        with self.assertRaisesRegex(ValueError,'Release'):verify_internal_buttons(self.screen,self.tags)
    def test_orphan_tag_is_rejected(self):
        tree=E.parse(str(self.screen));tree.xpath('//Hmi.Event.FunctionListEntryParameter/LinkList/Value/Name')[0].text='MissingTag';tree.write(str(self.screen))
        with self.assertRaisesRegex(ValueError,'tag mismatch'):verify_internal_buttons(self.screen,self.tags)
    def test_external_connection_is_rejected(self):
        tree=E.parse(str(self.tags));E.SubElement(tree.xpath('//Hmi.Tag.Tag/LinkList')[0],'Connection',TargetID='@OpenLink');tree.write(str(self.tags))
        with self.assertRaisesRegex(ValueError,'internal Bool'):verify_internal_buttons(self.screen,self.tags)

if __name__=='__main__':unittest.main()
