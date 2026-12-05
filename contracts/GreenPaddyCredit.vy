# pragma version 0.4.3
"""
@title GreenPaddyCredit
@notice ERC-20 carbon credit for low-emission (AWD) rice in the Mekong Delta.
        1 token = 1 t CO2e, 18 decimals. Specification: docs/interfaces.md (v0.8).
@dev Only hashes go on-chain: fieldHash = keccak256("<salt>:<canonical field ID>") is computed
     off-chain with one registry salt; the evidence hash is the SHA-256 of the evidence file.
     A cooperative must publish its claim (submitReport) before a verifier's signed approval
     can mint against it (approveAndMint). Credits always go to the field's registered
     cooperative, never to msg.sender, so copying an approval only costs the copier gas.
"""

# ---------------------------------------------------------------- constants

NAME: constant(String[32]) = "GreenPaddy Credit"
SYMBOL: constant(String[8]) = "GPC"
DECIMALS: constant(uint8) = 18

# Cap per season: 6 t CO2e per hectare (above the highest field-study value of about 5.2).
# Registered area is stored in hundredths of a hectare, so the cap is area * MAX_PER_HA // 100.
MAX_PER_HA: public(constant(uint256)) = 6 * 10**18

# ---------------------------------------------------------------- events

event Transfer:
    sender: indexed(address)
    receiver: indexed(address)
    value: uint256

event Approval:
    owner: indexed(address)
    spender: indexed(address)
    value: uint256

event FieldRegistered:
    fieldHash: indexed(bytes32)
    cooperative: indexed(address)
    registeredArea: uint256

event ReportSubmitted:
    fieldSeasonKey: indexed(bytes32)
    cooperative: indexed(address)
    amount: uint256
    evidenceHash: bytes32

event CreditsMinted:
    fieldSeasonKey: indexed(bytes32)
    cooperative: indexed(address)
    amount: uint256
    evidenceHash: bytes32
    verifier: address
    nonce: bytes32

event CreditRetired:
    buyer: indexed(address)
    amount: uint256
    beneficiary: String[64]

event VerifierSet:
    verifier: indexed(address)
    allowed: bool

event AdminChanged:
    previousAdmin: indexed(address)
    newAdmin: indexed(address)

# ---------------------------------------------------------------- storage

totalSupply: public(uint256)
balanceOf: public(HashMap[address, uint256])
allowance: public(HashMap[address, HashMap[address, uint256]])

admin: public(address)
isVerifier: public(HashMap[address, bool])
fieldCooperative: public(HashMap[bytes32, address])   # fieldHash -> cooperative (zero = not registered)
registeredArea: public(HashMap[bytes32, uint256])     # fieldHash -> area in 0.01 ha
credited: public(HashMap[bytes32, bool])              # fieldSeasonKey -> already minted
reportedAmount: public(HashMap[bytes32, uint256])     # fieldSeasonKey -> claimed amount (0 = no report)
reportedEvidence: public(HashMap[bytes32, bytes32])   # fieldSeasonKey -> claimed evidence hash
usedEvidence: public(HashMap[bytes32, bool])          # evidenceHash -> already earned credits
usedNonces: public(HashMap[bytes32, bool])            # nonce -> already used


@deploy
def __init__():
    self.admin = msg.sender
    log AdminChanged(previousAdmin=empty(address), newAdmin=msg.sender)


# ---------------------------------------------------------------- ERC-20 metadata

@external
@view
def name() -> String[32]:
    return NAME


@external
@view
def symbol() -> String[8]:
    return SYMBOL


@external
@view
def decimals() -> uint8:
    return DECIMALS


# ---------------------------------------------------------------- ERC-20

@external
def transfer(receiver: address, amount: uint256) -> bool:
    self._transfer(msg.sender, receiver, amount)
    return True


@external
def approve(spender: address, amount: uint256) -> bool:
    self.allowance[msg.sender][spender] = amount
    log Approval(owner=msg.sender, spender=spender, value=amount)
    return True


@external
def transferFrom(owner: address, receiver: address, amount: uint256) -> bool:
    assert self.allowance[owner][msg.sender] >= amount, "insufficient allowance"
    self.allowance[owner][msg.sender] -= amount
    self._transfer(owner, receiver, amount)
    return True


# ---------------------------------------------------------------- admin

@external
def setVerifier(verifier: address, allowed: bool):
    assert msg.sender == self.admin, "not admin"
    self.isVerifier[verifier] = allowed
    log VerifierSet(verifier=verifier, allowed=allowed)


@external
def transferAdmin(newAdmin: address):
    assert msg.sender == self.admin, "not admin"
    assert newAdmin != empty(address), "zero address"
    log AdminChanged(previousAdmin=self.admin, newAdmin=newAdmin)
    self.admin = newAdmin


@external
def registerField(fieldHash: bytes32, cooperative: address, registeredArea: uint256):
    # Checks in order (interfaces v0.8): not admin -> zero area -> field exists.
    assert msg.sender == self.admin, "not admin"
    assert registeredArea > 0, "zero area"
    assert self.fieldCooperative[fieldHash] == empty(address), "field exists"
    # Extra guard, not in v0.8: a zero cooperative would leave the field looking unregistered.
    assert cooperative != empty(address), "zero address"
    self.fieldCooperative[fieldHash] = cooperative
    self.registeredArea[fieldHash] = registeredArea
    log FieldRegistered(fieldHash=fieldHash, cooperative=cooperative, registeredArea=registeredArea)


# ---------------------------------------------------------------- report and mint

@external
def submitReport(fieldHash: bytes32, season: uint256, amount: uint256, evidenceHash: bytes32):
    # Checks in order (interfaces v0.8, section 2). The first failing check decides the message.
    coop: address = self.fieldCooperative[fieldHash]
    assert coop != empty(address), "field not registered"
    assert amount > 0, "zero amount"
    assert msg.sender == coop, "not cooperative"
    key: bytes32 = keccak256(abi_encode(fieldHash, season))
    assert not self.credited[key], "already credited"
    assert amount <= self.registeredArea[fieldHash] * MAX_PER_HA // 100, "over cap"

    self.reportedAmount[key] = amount
    self.reportedEvidence[key] = evidenceHash
    log ReportSubmitted(fieldSeasonKey=key, cooperative=coop, amount=amount, evidenceHash=evidenceHash)


@external
def approveAndMint(
    fieldHash: bytes32,
    season: uint256,
    amount: uint256,
    evidenceHash: bytes32,
    nonce: bytes32,
    v: uint8,
    r: bytes32,
    s: bytes32,
):
    # The 8 checks of interfaces v0.8, in exactly this order.
    coop: address = self.fieldCooperative[fieldHash]
    assert coop != empty(address), "field not registered"                      # 1
    assert amount > 0, "zero amount"                                            # 2
    key: bytes32 = keccak256(abi_encode(fieldHash, season))
    assert not self.credited[key], "already credited"                           # 3
    assert self.reportedAmount[key] > 0, "no report"                            # 4
    assert amount <= self.reportedAmount[key] and evidenceHash == self.reportedEvidence[key], "report mismatch"  # 5
    assert not self.usedEvidence[evidenceHash], "evidence used"                 # 6
    assert not self.usedNonces[nonce], "nonce used"                             # 7

    # 8: the signed message must match docs/week3/onchain_example.py approval_hash() exactly.
    digest: bytes32 = keccak256(abi_encode(key, amount, evidenceHash, nonce, chain.id, self))
    prefixed: bytes32 = keccak256(concat(b"\x19Ethereum Signed Message:\n32", digest))
    signer: address = ecrecover(prefixed, v, r, s)
    # ecrecover returns the empty address for an invalid signature; never trust it.
    assert signer != empty(address) and self.isVerifier[signer], "bad signature"

    self.credited[key] = True
    self.usedEvidence[evidenceHash] = True
    self.usedNonces[nonce] = True
    self._mint(coop, amount)
    log CreditsMinted(
        fieldSeasonKey=key,
        cooperative=coop,
        amount=amount,
        evidenceHash=evidenceHash,
        verifier=signer,
        nonce=nonce,
    )


# ---------------------------------------------------------------- retire

@external
def retire(amount: uint256, beneficiary: String[64]):
    # Retiring burns the credits, so a retired tonne can never move or be retired again.
    assert amount > 0, "zero amount"
    assert self.balanceOf[msg.sender] >= amount, "insufficient balance"
    self.balanceOf[msg.sender] -= amount
    self.totalSupply -= amount
    log Transfer(sender=msg.sender, receiver=empty(address), value=amount)
    log CreditRetired(buyer=msg.sender, amount=amount, beneficiary=beneficiary)


# ---------------------------------------------------------------- internal

@internal
def _transfer(sender: address, receiver: address, amount: uint256):
    assert self.balanceOf[sender] >= amount, "insufficient balance"
    # Burning goes through retire(); a transfer to the empty address would hide supply.
    assert receiver != empty(address), "zero address"
    self.balanceOf[sender] -= amount
    self.balanceOf[receiver] += amount
    log Transfer(sender=sender, receiver=receiver, value=amount)


@internal
def _mint(receiver: address, amount: uint256):
    self.totalSupply += amount
    self.balanceOf[receiver] += amount
    log Transfer(sender=empty(address), receiver=receiver, value=amount)
