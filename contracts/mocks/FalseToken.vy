# pragma version 0.4.3
"""
@title FalseToken (test mock; never deployed outside tests)
@notice A non-standard payment token whose transferFrom returns False instead of reverting.
        The only way to reach the marketplace's "payment failed" message (interfaces section 3).
"""

balanceOf: public(HashMap[address, uint256])


@external
def approve(spender: address, amount: uint256) -> bool:
    return True


@external
def transfer(receiver: address, amount: uint256) -> bool:
    return False


@external
def transferFrom(owner: address, receiver: address, amount: uint256) -> bool:
    return False
