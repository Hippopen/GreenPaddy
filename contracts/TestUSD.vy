# pragma version 0.4.3
"""
@title TestUSD
@notice Test stablecoin used to pay for credits on the GreenPaddy marketplace (Anvil and Sepolia
        only; it has no value). Standard ERC-20 with 18 decimals, plus mint() for the admin to hand
        out test money. Specification: docs/interfaces.md section 4.
@dev Revert messages are the same as the credit token's: "insufficient balance",
     "insufficient allowance", "not admin", "zero address".
"""

NAME: constant(String[32]) = "GreenPaddy Test USD"
SYMBOL: constant(String[8]) = "TUSD"
DECIMALS: constant(uint8) = 18

event Transfer:
    sender: indexed(address)
    receiver: indexed(address)
    value: uint256

event Approval:
    owner: indexed(address)
    spender: indexed(address)
    value: uint256

totalSupply: public(uint256)
balanceOf: public(HashMap[address, uint256])
allowance: public(HashMap[address, HashMap[address, uint256]])
admin: public(address)


@deploy
def __init__():
    self.admin = msg.sender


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


@external
def mint(to: address, amount: uint256):
    assert msg.sender == self.admin, "not admin"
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
    # Allowance first, then balance: the same order as GreenPaddyCredit, so a buyer who has not
    # approved the marketplace always sees "insufficient allowance" (interfaces section 3).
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
