from pcsbridge.service import Service

def test_unknown_arguments_are_not_silently_ignored():
    r=Service().call('health',execute_arbitrary_script='no')
    assert not r['ok'] and r['error']['code']=='INVALID_ARGUMENT'
    assert r['error']['details']['unknown']==['execute_arbitrary_script']

def test_mandatory_snapshot_and_source_digests_cannot_be_omitted():
    r=Service().call('native_verify',filename='some.pro',intent_file='intent.json',intent_sha256='abc')
    assert not r['ok'] and 'sha256' in r['error']['details']['missing']

def test_boolean_does_not_satisfy_integer_contract():
    r=Service().call('page',filename='some.pro',sha256='x',page=True)
    assert not r['ok'] and r['error']['code']=='INVALID_ARGUMENT'
