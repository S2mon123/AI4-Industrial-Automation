from pcsbridge.graphics import stroke_union,compare_strokes

def test_graphic_merge_split_and_duplicate_overlap_preserve_exact_strokes():
    spec={'lines':[{'points_mm':[[0,0],[10,0]]},{'points_mm':[[5,0],[15,0]]},{'points_mm':[[15,0],[15,10]]}]}
    native={'lines':[{'electrical':False,'points_mm':[[15,10,0],[15,0,0],[8,0,0],[0,0,0]]}]}
    assert compare_strokes(spec,native)['status']=='PASS'

def test_graphic_gap_added_stroke_and_electric_substitution_fail():
    spec={'lines':[{'points_mm':[[0,0],[10,0]]}]}
    native={'lines':[{'electrical':False,'points_mm':[[0,0],[4,0]]},{'electrical':False,'points_mm':[[5,0],[10,0]]}]}
    assert compare_strokes(spec,native)['status']=='FAIL'
    native={'lines':[{'electrical':False,'points_mm':[[0,0],[10,0],[10,1]]}]}
    assert compare_strokes(spec,native)['status']=='FAIL'
    native={'lines':[{'electrical':True,'points_mm':[[0,0],[10,0]]}]}
    assert compare_strokes(spec,native)['status']=='FAIL'

def test_reversed_diagonal_strokes_use_exact_integer_geometry():
    assert stroke_union([[[0,0],[3,7]]])==stroke_union([[[3,7],[0,0]]])
    assert stroke_union([[[0,0],[3,7]]])!=stroke_union([[[0,0],[3.001,7]]])

def test_projected_matching_stroke_on_another_plane_is_rejected():
    spec={'lines':[{'points_mm':[[0,0],[10,0]]}]}
    native={'lines':[{'electrical':False,'points_mm':[[0,0,1],[10,0,1]]}]}
    assert compare_strokes(spec,native)['status']=='FAIL'
