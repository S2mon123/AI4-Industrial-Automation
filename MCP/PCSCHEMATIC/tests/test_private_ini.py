import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('prepare_private',Path(__file__).resolve().parents[1]/'scripts/prepare_private_installation.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

@pytest.mark.parametrize('encoding',['utf16','utf8','utf-8-sig'])
def test_private_ini_preserves_encoding_and_line_endings(encoding):
    text='[General]\r\nAutoSaveOn=Yes\r\nCacheDirectory=C:\\old\\cache\r\nLibrary=C:\\old\\SYMBOL\r\n'
    result=module.rewrite_ini(text.encode(encoding),'C:\\old','E:\\private',main=True).decode(encoding)
    assert result=='[General]\r\nAutoSaveOn=No\r\nCacheDirectory=%SYSDIR%CACHE\\SYMBOLS\\\r\nLibrary=E:\\private\\SYMBOL\r\n'
