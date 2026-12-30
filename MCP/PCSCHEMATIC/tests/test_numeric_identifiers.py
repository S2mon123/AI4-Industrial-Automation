import pytest
from pcsbridge.offline import parse
from pcsbridge.errors import BridgeError

def test_real_numeric_catalog_identifiers_are_not_treated_as_geometry():
    data=b'.PCsCADProject test.pro V17.0\n.PageNo 1\n.Art 4011209296428 0 0 0 0 0 18 12 0 0 0\n.end\n'
    assert parse(data)['pages'][0]['records'][0][1][1]=='4011209296428'

def test_numeric_identifier_exception_does_not_weaken_coordinate_bounds():
    data=b'.PCsCADProject test.pro V17.0\n.PageNo 1\n.Text 4011209296428 9000000000000 0 0 0 0 18 12 0 0 0\n.end\n'
    with pytest.raises(BridgeError):parse(data)
