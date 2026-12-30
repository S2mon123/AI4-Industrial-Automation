import pytest
from pcsbridge.symbol_text import decode_symbol,geometry
from pcsbridge.offline import decode as decode_pro
from pcsbridge.errors import BridgeError

def test_legacy_symbol_titles_are_read_without_weakening_project_decoder():
    raw='.PCsCADSymbol a.SYM 0\n.Title "Udgang æøå" 1030\n.con 1 1000 2000 0\n'.encode('cp1252')
    text,source=decode_symbol(raw)
    assert 'æøå' in text and source['encoding']=='cp1252'
    assert geometry(raw)['pin_positions_mm']==[[1,2]]
    with pytest.raises(BridgeError):decode_pro(raw)

def test_symbol_header_binary_and_nonfinite_geometry_are_refused():
    for raw in [b'not a symbol',b'.PCsCADSymbol x\n\x00binary',b'.PCsCADSymbol x\n.con 1 nan 0 0']:
        with pytest.raises(BridgeError):geometry(raw)
    value=geometry(b'.PCsCADSymbol x\n.arc 1 0 0 0 0 0 7500 0 3600 250\n')
    assert value['bounds_mm']==[-7.5,-7.5,7.5,7.5]
