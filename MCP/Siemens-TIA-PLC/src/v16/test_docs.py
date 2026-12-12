import hashlib,json,tempfile,unittest
from pathlib import Path
from docs import Documentation

class LocalDocumentation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        html=self.root/'html/Guide/a/page.htm';html.parent.mkdir(parents=True);html.write_bytes(b'<html>Importing block</html>')
        data=[{'id':'Guide:a/page.htm','package':'Guide.zip','member':'a/page.htm',
               'title':'Importing block','text':'LAD blocks import XML',
               'source_sha256':hashlib.sha256(html.read_bytes()).hexdigest()}]
        for name,value in [('manifest',{'version':16,'api_docs':[{'file':'API.xml','sha256':'source-hash'}]}),
                           ('topics',data),('api',[{'member':'M:Compile','text':'Compile offline','assembly_doc':'API.xml'}])]:
            (self.root/(name+'.json')).write_text(json.dumps(value),encoding='utf-8')
        self.docs=Documentation(self.root)
    def tearDown(self):self.tmp.cleanup()
    def test_chinese_alias_returns_source(self):
        r=self.docs.search('导入');self.assertEqual(r['results'][0]['id'],'Guide:a/page.htm');self.assertFalse(r['TIA_launched'])
    def test_paginated_text_and_hash(self):
        r=self.docs.topic('Guide:a/page.htm',0,5);self.assertEqual(r['text'],'LAD b');self.assertEqual(r['next_offset'],5)
        (self.root/'html/Guide/a/page.htm').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'hash'):self.docs.topic('Guide:a/page.htm')
    def test_unknown_or_arbitrary_path_rejected(self):
        with self.assertRaises(ValueError):self.docs.topic('../../other')
    def test_api_has_version_and_provenance(self):
        r=self.docs.api('M:Compile');self.assertEqual(r['version'],16);self.assertEqual(r['source_sha256'],'source-hash')

if __name__=='__main__':unittest.main()
