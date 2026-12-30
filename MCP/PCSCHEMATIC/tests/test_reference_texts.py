import pytest
from pcsbridge.reference_texts import validate,geometry_records
from pcsbridge.errors import BridgeError

def test_only_finite_unique_page_text_positions_are_allowed():
    p={'source':'a.pro','source_sha256':'x','snapshot':'a.json','snapshot_sha256':'y','edits':[{'page':1,'value':'I0.0','x_mm':50,'y_mm':60}]}
    validate(p);p['edits'].append(dict(p['edits'][0]))
    with pytest.raises(BridgeError):validate(p)
    p['edits']=p['edits'][:1];p['edits'][0]['x_mm']=float('nan')
    with pytest.raises(BridgeError):validate(p)

def test_stored_pin_and_wire_geometry_guard_excludes_only_page_text_positions():
    a=b'.PCsCADProject a V17.0\n.PageNo 1\n.Point 0 10 20\n.con 17 30 40\n.Text I0.0 50 60\n'
    assert geometry_records(a)==geometry_records(a.replace(b'I0.0 50 60',b'I0.0 50 70'))
    assert geometry_records(a)!=geometry_records(a.replace(b'.Point 0 10 20',b'.Point 0 10 21'))
    assert geometry_records(a)!=geometry_records(a.replace(b'.con 17 30 40',b'.con 17 31 40'))

def test_native_stroke_split_and_serial_index_normalization_are_not_geometry_changes():
    a=b'.PCsCADProject a V17.0\n.PageNo 1\n.polyline 0 0 0\n.Point 0 0 0 0 1\n.Point 0 10 0 0 2\n.end\n.con 17 10 0 0 0 2\n'
    b=b'.PCsCADProject a V17.0\n.PageNo 1\n.polyline 0 0 0\n.Point 0 0 0 0 3\n.Point 0 5 0 0 4\n.end\n.polyline 0 0 0\n.Point 0 5 0 0 4\n.Point 0 10 0 0 5\n.end\n.con 17 10 0 0 0 5\n'
    assert geometry_records(a)==geometry_records(b)
    assert geometry_records(a)!=geometry_records(b.replace(b'.polyline 0 0 0',b'.polyline 1 0 0'))
