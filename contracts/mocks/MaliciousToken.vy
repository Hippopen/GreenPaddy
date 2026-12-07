# pragma version 0.4.3
"""
@title MaliciousToken (test mock for T4-04; never deployed outside tests)
@notice A payment token whose transferFrom calls Marketplace.buy again before paying.
        Variant "bubble": the inner call is a normal extcall, so its revert bubbles up.
        Variant "swallow": the inner call uses raw_call(..., revert_on_failure=False) and only
        records whether it succeeded, so the outer buy can carry on.
"""

interface IMarket:
    def buy(listingId: uint256, amount: uint256): nonpayable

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

market: public(address)
listingId: public(uint256)
reenterAmount: public(uint256)
swallow: public(bool)
armed: public(bool)
reentryAttempted: public(bool)
innerCallSucceeded: public(bool)


@external
def mint(to: address, amount: uint256):
    self.totalSupply += amount
    self.balanceOf[to] += amount
    log Transfer(sender=empty(address), receiver=to, value=amount)


@external
def arm(market: address, listingId: uint256, amount: uint256, swallow: bool):
    self.market = market
    self.listingId = listingId
    self.reenterAmount = amount
    self.swallow = swallow
    self.armed = True


@external
def approve(spender: address, amount: uint256) -> bool:
    self.allowance[msg.sender][spender] = amount
    log Approval(owner=msg.sender, spender=spender, value=amount)
    return True


@external
def transfer(receiver: address, amount: uint256) -> bool:
    assert self.balanceOf[msg.sender] >= amount, "insufficient balance"
    self.balanceOf[msg.sender] -= amount
    self.balanceOf[receiver] += amount
    log Transfer(sender=msg.sender, receiver=receiver, value=amount)
    return True


@external
def transferFrom(owner: address, receiver: address, amount: uint256) -> bool:
    if self.armed:
        self.armed = False                       # one re-entry attempt only
        self.reentryAttempted = True
        if self.swallow:
            ok: bool = raw_call(
                self.market,
                abi_encode(self.listingId, self.reenterAmount, method_id=method_id("buy(uint256,uint256)")),
                revert_on_failure=False,
            )
            self.innerCallSucceeded = ok
        else:
            extcall IMarket(self.market).buy(self.listingId, self.reenterAmount)
            self.innerCallSucceeded = True
    assert self.allowance[owner][msg.sender] >= amount, "insufficient allowance"
    assert self.balanceOf[owner] >= amount, "insufficient balance"
    self.allowance[owner][msg.sender] -= amount
    self.balanceOf[owner] -= amount
    self.balanceOf[receiver] += amount
    log Transfer(sender=owner, receiver=receiver, value=amount)
    return True
