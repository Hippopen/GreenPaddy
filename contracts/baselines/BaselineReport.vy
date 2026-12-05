# pragma version 0.4.3
"""
@title BaselineReport (experimental control for T1-05; not part of GreenPaddy)
@notice Full data on-chain. submitReport stores the raw field ID, the owner's name, the plot
        coordinates and the evidence file itself, where GreenPaddyCredit stores only the claimed
        amount and a 32-byte evidence hash. T1-05 compares the gas of the same 10 reports at
        256 B, 1 KB and 4 KB of evidence, and counts personal fields readable on-chain.
@dev Same checks as GreenPaddyCredit.submitReport (registered, zero amount, cooperative, cap),
     so the difference in gas comes from what is stored.
"""

MAX_PER_HA: constant(uint256) = 6 * 10**18

struct RawReport:
    fieldId: String[32]        # personal field 1: the plot's cadastral ID in clear text
    ownerName: String[64]      # personal field 2
    latitude: int256           # personal field 3 (with longitude), degrees * 10**6
    longitude: int256
    amount: uint256
    evidence: Bytes[4096]      # the evidence file itself

event FieldRegistered:
    fieldKey: indexed(bytes32)
    cooperative: indexed(address)
    registeredArea: uint256

event ReportSubmitted:
    fieldSeasonKey: indexed(bytes32)
    cooperative: indexed(address)
    amount: uint256

admin: public(address)
fieldCooperative: public(HashMap[bytes32, address])   # keccak256(fieldId) -> cooperative
registeredArea: public(HashMap[bytes32, uint256])     # 0.01 ha
reports: public(HashMap[bytes32, RawReport])          # fieldSeasonKey -> full report


@deploy
def __init__():
    self.admin = msg.sender


@external
def registerField(fieldId: String[32], cooperative: address, registeredArea: uint256):
    assert msg.sender == self.admin, "not admin"
    assert registeredArea > 0, "zero area"
    fk: bytes32 = keccak256(fieldId)
    assert self.fieldCooperative[fk] == empty(address), "field exists"
    self.fieldCooperative[fk] = cooperative
    self.registeredArea[fk] = registeredArea
    log FieldRegistered(fieldKey=fk, cooperative=cooperative, registeredArea=registeredArea)


@external
def submitReport(
    fieldId: String[32],
    ownerName: String[64],
    latitude: int256,
    longitude: int256,
    season: uint256,
    amount: uint256,
    evidence: Bytes[4096],
):
    fk: bytes32 = keccak256(fieldId)
    coop: address = self.fieldCooperative[fk]
    assert coop != empty(address), "field not registered"
    assert amount > 0, "zero amount"
    assert msg.sender == coop, "not cooperative"
    assert amount <= self.registeredArea[fk] * MAX_PER_HA // 100, "over cap"
    key: bytes32 = keccak256(abi_encode(fk, season))
    self.reports[key] = RawReport(
        fieldId=fieldId,
        ownerName=ownerName,
        latitude=latitude,
        longitude=longitude,
        amount=amount,
        evidence=evidence,
    )
    log ReportSubmitted(fieldSeasonKey=key, cooperative=coop, amount=amount)
