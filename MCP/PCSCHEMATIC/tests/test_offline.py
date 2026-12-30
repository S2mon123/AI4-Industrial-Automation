import pytest
from pcsbridge.offline import parse,summary,primitives
from pcsbridge.errors import BridgeError

def pro(extra=''):
    return ('.PCsCADProject sample V17.0\n.PageNo 1\n.Title sample\n.polyline 0 0 0 0 1 0 0 250 0 0 0\n.Point 0 0 0\n.Point 0 5000 0\n.end\n'+extra).encode()

def test_primitives_and_unknown_coverage():
    d=parse(pro('.unsupported_curve 10 20\n'));r=primitives(d,1)
    assert r['entities'][0]['end']==(5,0)
    assert r['coverage']['status']=='PARTIAL'
    assert r['coverage']['unknown'][0]['tag']=='.unsupported_curve'
    assert r['coverage']['unknown'][0]['line']==8
    assert not r['coverage']['native_semantics_verified']

@pytest.mark.parametrize('record',['.Point 0 nan 0','.Point 0 inf 1','.com X','.arc 0 0 0 0 0 0 -3 0 0 0 0 0 0','.Title "unclosed','.Point 0 1e999 0'])
def test_malformed_rejected(record):
    with pytest.raises(BridgeError):parse(pro(record+'\n'))

def test_utf16_and_version_fidelity():
    d=parse(pro().decode().encode('utf16'))
    assert summary(d)['header_version']=='V17.0'
    assert summary(d)['tier']=='offline-text-parse'

def test_binary_and_unknown_version():
    for b in (b'PK\x03\x04',pro().replace(b'V17.0',b'V26.0')):
        with pytest.raises(BridgeError):parse(b)
