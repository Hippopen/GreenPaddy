# pragma version 0.4.3
"""
@title BaselineMint (experimental control for T1-03; not part of GreenPaddy)
@notice Signature-only issuance. mint(to, amount, v, r, s) checks one thing: that a trusted
        verifier signed keccak256(abi_encode(to, amount)) with the EIP-191 prefix.
        There is no field registry, public report, nonce, evidence check, chain or contract
        binding, and no once-per-field-season rule. T1-03 runs the same 8 attacks on this
        contract and on GreenPaddyCredit to show which attacks the extra checks block.
@dev Same ERC-20 behaviour as GreenPaddyCredit, so balances can be compared directly.
"""

event Transfer:
    sender: indexed(address)
    receiver: indexed(address)
    value: uint256

event Approval:
    owner: indexed(address)
    spender: indexed(address)
    value: uint256

event VerifierSet:
    verifier: indexed(address)
    allowed: bool

totalSupply: public(uint256)
balanceOf: public(HashMap[address, uint256])
allowance: public(HashMap[address, HashMap[address, uint256]])
admin: public(address)
isVerifier: public(HashMap[address, bool])


@deploy
def __init__():
    self.admin = msg.sender


@external
def setVerifier(verifier: address, allowed: bool):
    assert msg.sender == self.admin, "not admin"
    self.isVerifier[verifier] = allowed
    log VerifierSet(verifier=verifier, allowed=allowed)


@external
def mint(to: address, amount: uint256, v: uint8, r: bytes32, s: bytes32):
    digest: bytes32 = keccak256(abi_encode(to, amount))
    prefixed: bytes32 = keccak256(concat(b"\x19Ethereum Signed Message:\n32", digest))
    signer: address = ecrecover(prefixed, v, r, s)
    assert signer != empty(address) and self.isVerifier[signer], "bad signature"
    self.totalSupply += amount
    self.balanceOf[to] += amount
    log Transfer(sender=empty(address), receiver=to, value=amount)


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


@internal
def _transfer(sender: address, receiver: address, amount: uint256):
    assert self.balanceOf[sender] >= amount, "insufficient balance"
    assert receiver != empty(address), "zero address"
    self.balanceOf[sender] -= amount
    self.balanceOf[receiver] += amount
    log Transfer(sender=sender, receiver=receiver, value=amount)
