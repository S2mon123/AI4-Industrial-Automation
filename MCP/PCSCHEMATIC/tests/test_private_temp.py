from pathlib import Path
import os,tempfile
import pytest
from pcsbridge.environment import isolate_worker_temp,pdf_scratch_parent
from pcsbridge.errors import BridgeError

def test_private_worker_resets_preinitialized_python_temp_cache(tmp_path,monkeypatch):
    monkeypatch.setenv('TEMP',str(tmp_path/'foreign'));monkeypatch.setenv('TMP',str(tmp_path/'foreign'))
    monkeypatch.setattr(tempfile,'tempdir',str(tmp_path/'preset-cache'))
    result=isolate_worker_temp(tmp_path)
    assert result['isolated'] and Path(tempfile.gettempdir())==tmp_path/'vendor-temp'
    assert os.environ['TEMP']==os.environ['TMP']==str(tmp_path/'vendor-temp')

def test_unicode_or_space_runtime_uses_its_own_volume_for_ascii_pdf_staging(tmp_path,monkeypatch):
    monkeypatch.delenv('PCSCHEMATIC_BATCH_SCRATCH',raising=False)
    runtime=tmp_path/'中文 space';runtime.mkdir()
    parent,policy=pdf_scratch_parent(runtime)
    assert parent==Path(runtime.anchor) and policy=='task-volume-ascii-fallback'

def test_invalid_explicit_pdf_scratch_is_not_silently_replaced(tmp_path,monkeypatch):
    scratch=tmp_path/'bad space';scratch.mkdir();monkeypatch.setenv('PCSCHEMATIC_BATCH_SCRATCH',str(scratch))
    with pytest.raises(BridgeError) as error:pdf_scratch_parent(tmp_path)
    assert error.value.code=='BATCH_PATH_UNSUPPORTED'
