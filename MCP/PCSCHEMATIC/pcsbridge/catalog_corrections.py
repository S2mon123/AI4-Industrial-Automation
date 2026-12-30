"""Narrow, evidenced corrections to native placement, never to vendor source files."""
OVERLOAD_SYMBOL_SHA256='29c67df4da744b48b3e3e3f869264a23c1a861948f374733af311c20d889167c'
OVERLOAD_ARTICLE='4011209393073'
OVERLOAD_DATABASE='232276a2f30d3895c8c68a39b322a5a9c9e1a7b0ded37255a2866a2c2b91351a'
def contact_corrections(article,database,definitions,pindata):
    if article!=OVERLOAD_ARTICLE:return {}
    from .errors import BridgeError
    if database!=OVERLOAD_DATABASE or definitions!='H7309-03;07-09-03A01;07-09KC3' or pindata!='1,2,3,4,5,6;95,96;97,98':
        raise BridgeError('CATALOG_CORRECTION_REVIEW','Overload record differs from the source-specific reviewed contact correction.')
    source='https://cache.industry.siemens.com/dl/files/084/6009084/att_931922/v1/sirius_classic_EN_201710161359513720.pdf'
    return {
        1:{'rule':'V17-3RU1116-95-96-NC-v1','original_sha256':'440e63e475a988e4a293298e0696da6309466c6b32dc49f6ada74d5f6104ec04',
           'replacement_relative':'EN60617/07-02-03.SYM','replacement_sha256':'3186222ef4bb663489c6f68635c6263c9ec7287b889c87eaad13053633b045a1',
           'expected_symbol_type':5,'contact_role':'NC overload healthy, opens on trip','pin_names':['95','96'],'source':source,'section':'4.5.3 Fig.4-27: 95/96 NC'},
        2:{'rule':'V17-3RU1116-97-98-NO-v1','original_sha256':'266a79075dab8d5b98ef782c02d430d486dfdbebf898cd6cbbb6d7338a0292af',
           'replacement_relative':'EN60617/07-02-01.SYM','replacement_sha256':'89746fdd13f0fa6c8a97e5cce76afb9fbba9ae51c6418ac0c604034b8bb37de0',
           'expected_symbol_type':4,'contact_role':'NO overload trip status, closes on trip','pin_names':['97','98'],'source':source,'section':'4.5.3 Fig.4-27: 97/98 NO'}}
def pin_assignment(article,index,symbol_sha256):
    if (article,index,symbol_sha256)!=('4011209393073',0,OVERLOAD_SYMBOL_SHA256):return None
    return {'rule':'V17-H7309-03-duplicate-5-v1','original_names':['1','2','3','4','5','5'],
            'original_positions_mm':[[-5,7.5],[-5,-7.5],[0,7.5],[0,-7.5],[5,-7.5],[5,7.5]],
            'catalog_to_native_index':[0,1,2,3,5,4],
            'source':'https://cache.industry.siemens.com/dl/files/084/6009084/att_931922/v1/sirius_classic_EN_201710161359513720.pdf',
            'source_section':'4.5.3, Fig.4-27, manual page 4-43: 1L1/3L2/5L3 above, 2T1/4T2/6T3 below',
            'scope':'Exact source symbol hash and article only; change output connection PinName properties, retain original library bytes.'}
