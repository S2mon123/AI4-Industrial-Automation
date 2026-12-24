import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.core import Problem
from src.documentation import capabilities, search


class HelpTests(unittest.TestCase):
    def test_help(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"AUTOSHOP_HELP_ROOT": folder}),
        ):
            Path(folder, "sample.html").write_bytes(
                '<meta charset="gb2312"><style>bad API</style><p>导出变量表</p><script>bad API</script>'.encode(
                    "gb2312"
                )
            )
            self.assertEqual(
                search("autoshop", "导出")["results"][0]["excerpt"], "导出变量表"
            )
            self.assertEqual(search("autoshop", "bad API")["matches"], 0)
            self.assertEqual(
                len(search("autoshop", "导出")["results"][0]["sha256"]), 64
            )

    def test_no_configuration(self):
        with patch.dict(os.environ, {"AUTOSHOP_HELP_ROOT": ""}):
            self.assertRaises(Problem, search, "autoshop", "API")

    def test_dll_hint(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"AUTOSHOP_ROOT": folder}),
        ):
            Path(folder, "APipe.dll").touch()
            a = capabilities()["products"]["autoshop"]
            self.assertEqual(a["authoring"], "NOT_VERIFIED")
            self.assertEqual(a["component_hints"], ["APipe.dll"])
