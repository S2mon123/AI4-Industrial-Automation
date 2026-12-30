"""Compatibility diagnostic for an unverified V17 general relationship API."""
def probe(adapter,folder):
    return {'status':'BLOCKED','capability':'general-native-connection-list-and-IsMetaconnected','reason':'On the V17.0.2.56 acceptance station the general list method is unimplemented and IsMetaconnected does not pass wired positive controls. These methods are not used to claim connection proof.','recommended_operations':['native_measurement_matrix','native_net_review'],'native_started':False,'registry_modified':False,'research_code_not_default':True}
