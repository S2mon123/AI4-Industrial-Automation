"""Native API policy is versioned independently of transport and offline PRO parsing."""
from dataclasses import dataclass
from .errors import BridgeError

@dataclass(frozen=True)
class Profile:
    major:int
    name:str
    coordinate_units_per_mm:int
    native_tested_build:str
    application_coclass:str='Application'

PROFILES={17:Profile(17,'PCSCHEMATIC Automation V17',1000,'17.0.2.56')}

def native_profile(major):
    if major not in PROFILES:
        raise BridgeError('VERSION_UNVERIFIED','This candidate implements native V17 only; other versions remain discovery/offline research.')
    return PROFILES[major]
