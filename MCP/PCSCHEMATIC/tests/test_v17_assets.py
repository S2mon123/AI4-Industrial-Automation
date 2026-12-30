import pytest
from unittest.mock import patch
from pcsbridge.config import Config
from pcsbridge.v17_assets import inventory,choose
from pcsbridge.errors import BridgeError

def test_asset_provenance_is_selected_installation_not_stored_legacy_format(tmp_path):
    root=tmp_path/'vendor';folder=root/'SYMBOL/PLC346';folder.mkdir(parents=True);file=folder/'PLC.SYM';file.write_bytes(b'.PCsCADSymbol PLC.SYM V10.0\n.end\n')
    cfg=Config(tmp_path/'work',tmp_path/'runtime',executable=root/'PCsELcad.exe')
    with patch('pcsbridge.v17_assets.selected',return_value={'major':17,'version':'17.0.2.56'}):
        result=inventory(cfg,'plc_symbols');item=result['items'][0]
        assert result['installation']['version']=='17.0.2.56' and item['stored_format_version']=='10.0'
        assert choose(cfg,'plc_symbols',item['relative'],item['sha256'])[0]==file
        with pytest.raises(BridgeError):choose(cfg,'plc_symbols','../outside.sym',item['sha256'])
        file.write_bytes(b'changed')
        with pytest.raises(BridgeError):choose(cfg,'plc_symbols',item['relative'],item['sha256'])

def test_v20_installation_cannot_be_labeled_as_v17_resources(tmp_path):
    cfg=Config(tmp_path,tmp_path,executable=tmp_path/'vendor/PCsELcad.exe')
    with patch('pcsbridge.v17_assets.selected',return_value={'major':20,'version':'20.0'}):
        with pytest.raises(BridgeError):inventory(cfg,'plc_symbols')
