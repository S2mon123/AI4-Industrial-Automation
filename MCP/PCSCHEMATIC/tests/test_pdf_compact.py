import hashlib
import pytest
from pypdf import PdfWriter,PdfReader
from pcsbridge.pdf_compact import compact_native
from pcsbridge.errors import BridgeError

def test_native_original_and_page_count_survive_lossless_dedup(tmp_path):
    original=tmp_path/'native.pdf';writer=PdfWriter();writer.add_blank_page(width=300,height=200);writer.add_metadata({'/Creator':'native-test'});writer.write(original)
    digest=hashlib.sha256(original.read_bytes()).hexdigest();result=compact_native({'file':str(original),'sha256':digest},tmp_path)
    assert result['native_original_sha256']==digest and hashlib.sha256(original.read_bytes()).hexdigest()==digest
    assert len(PdfReader(result['file']).pages)==1 and not result['postprocessing']['rasterized']
    assert PdfReader(result['file']).metadata.creator=='native-test'

def test_changed_native_pdf_cannot_be_optimized_as_reviewed(tmp_path):
    original=tmp_path/'native.pdf';original.write_bytes(b'changed')
    with pytest.raises(BridgeError):compact_native({'file':str(original),'sha256':'0'*64},tmp_path)
