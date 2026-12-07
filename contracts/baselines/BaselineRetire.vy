# pragma version 0.4.3
"""
@title BaselineRetire (experimental control for T1-04; not part of GreenPaddy)
@notice Event-only retirement. retire() emits CreditRetired but keeps the balance, so a
        "retired" tonne can still be transferred, listed or retired again. GreenPaddyCredit
        burns instead. T1-04 runs the same 200 random sequences on both and counts reuses.
@dev Same ERC-20 behaviour as GreenPaddyCredit. mint() exists only to give test accounts a
     starting balance; the admin is the test deployer.
"""

event Transfer:
    sender: indexed(address)
    receiver: indexed(address)
    value: uint256

event Approval:
    owner: indexed(address)
    spender: indexed(address)
    value: uint256

event CreditRetired:
    buyer: indexed(address)
    amount: uint256
    beneficiary: String[64]

totalSupply: public(uint256)
balanceOf: public(HashMap[address, uint256])
allowance: public(HashMap[address, HashMap[address, uint256]])
admin: public(address)


@deploy
def __init__():
    self.admin = msg.sender


@external
def mint(to: address, amount: uint256):
    # Test setup only.
    assert msg.sender == self.admin, "not admin"
    self.totalSupply += amount
    self.balanceOf[to] += amount
    log Transfer(sender=empty(address), receiver=to, value=amount)


@external
def retire(amount: uint256, beneficiary: String[64]):
    # Same checks as GreenPaddyCredit.retire, but nothing is burned.
    assert amount > 0, "zero amount"
    assert self.balanceOf[msg.sender] >= amount, "insufficient balance"
    log CreditRetired(buyer=msg.sender, amount=amount, beneficiary=beneficiary)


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
