import os
from pcsbridge.environment import vendor_environment

def test_native32_environment_is_private():
    before=dict(os.environ)
    fixed=vendor_environment(32)
    assert dict(os.environ)==before
    assert fixed['CommonProgramFiles'] and os.path.isdir(fixed['CommonProgramFiles'])
    assert fixed['ProgramFiles'] and os.path.isdir(fixed['ProgramFiles'])
    assert fixed.get('PATH')==before.get('PATH')

def test_native64_preserves_environment():
    assert vendor_environment(64)==dict(os.environ)
