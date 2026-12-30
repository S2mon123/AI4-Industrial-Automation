import copy
import pytest
from pcsbridge.errors import BridgeError
from pcsbridge.page_text_edit import validate,verify_stored_texts

def edit():return {'page':1,'value':'Exact note','source_position_mm':[25,255],'x_mm':25,'y_mm':270}
def source():return b'.PCsCADProject case V17.0\n.PageNo 1\n.Text "Exact note" 25000 255000 0 0 0 20 12 0 0 0\n.Text Other 40000 200000 0 0 0 18 12 0 0 0\n.end\n'

def test_only_exact_display_position_changes_are_accepted():
    validate([edit()])
    changed=source().replace(b'25000 255000',b'25000 270000')
    assert verify_stored_texts(source(),changed,[edit()])
    for bad in [changed.replace(b'Text Other',b'Text Replaced'),changed.replace(b'20 12',b'22 12'),changed.replace(b'0 20 12',b'1 20 12')]:
        with pytest.raises(BridgeError):verify_stored_texts(source(),bad,[edit()])

def test_unknown_value_or_ambiguous_selector_is_never_guessed():
    wrong=edit();wrong['source_position_mm']=[24,255]
    with pytest.raises(BridgeError) as e:verify_stored_texts(source(),source(),[wrong])
    assert e.value.code=='AMBIGUOUS_TEXT'
    duplicate=source().replace(b'.Text Other',b'.Text "Exact note" 25000 255000 0 0 0 20 12 0 0 0\n.Text Other')
    with pytest.raises(BridgeError):verify_stored_texts(duplicate,duplicate,[edit()])

def test_page_text_contract_rejects_identity_style_duplicates_and_nonfinite_input():
    for extra in ['font','height_mm','rotation','new_value','execute']:
        e=edit();e[extra]='forbidden'
        with pytest.raises(BridgeError):validate([e])
    with pytest.raises(BridgeError):validate([edit(),edit()])
    for value in [float('nan'),float('inf'),True]:
        e=edit();e['x_mm']=value
        with pytest.raises(BridgeError):validate([e])
