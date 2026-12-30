from pcsbridge.measurements import stored_design_records

def project(state=16,value='/3.2',position=1000):
    return ('.PCsCADProject test.pro V17.0\n.PageNo 1\n.SignalRef '+value+' '+str(position)+' 2000 0 0 0 18 12 5 0 '+str(state)+' 0 0 0 0 0 0 0\n.Text hello 2000 2000 0 0 0 18 12 0 0 0\n.end\n').encode()

def test_only_documented_observed_derived_reference_state_bit_is_normalized():
    assert stored_design_records(project(16))==stored_design_records(project(0))
    assert stored_design_records(project(17))!=stored_design_records(project(0))
    assert stored_design_records(project(value='/4.2'))!=stored_design_records(project())
    assert stored_design_records(project(position=1100))!=stored_design_records(project())

def test_original_page_text_changes_are_detected_separately():
    assert stored_design_records(project())[1]!=stored_design_records(project().replace(b'.Text hello',b'.Text changed'))[1]


def single_ref(state=2,value='""',position=47500):
    return ('.PCsCADProject test.pro V17.0\n.PageNo 5\n.SingleRef '+value+' '+str(position)+' 222000 0 0 16711680 18 12 0 0 '+str(state)+' 0 0 0 0 0 0 0\n.end\n').encode()


def test_empty_plc_single_ref_cache_bit16_is_the_only_new_exception():
    assert stored_design_records(single_ref(2))==stored_design_records(single_ref(18))
    for state in (0,3,130,258):
        assert stored_design_records(single_ref(2))!=stored_design_records(single_ref(state))
    assert stored_design_records(single_ref(2))!=stored_design_records(single_ref(18,position=48000))
    assert stored_design_records(single_ref(2))!=stored_design_records(single_ref(18).replace(b'16711680',b'0'))
    assert stored_design_records(single_ref(2))!=stored_design_records(single_ref(18).replace(b'18 12 0',b'20 12 0'))


def test_explicit_single_reference_value_and_unknown_record_are_not_normalized():
    assert stored_design_records(single_ref(2,value='/6.1'))!=stored_design_records(single_ref(18,value='/6.1'))
    assert stored_design_records(single_ref(2))!=stored_design_records(single_ref(18,value='/6.1'))
    assert stored_design_records(single_ref(2).replace(b'.SingleRef',b'.Text'))!=stored_design_records(single_ref(18).replace(b'.SingleRef',b'.Text'))
