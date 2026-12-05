# pragma version 0.4.3
"""
@title Marketplace
@notice Fixed-price market for GreenPaddy credits, paid in TestUSD. Specification:
        docs/interfaces.md section 3 (v0.8/v0.9) and the Week 4 step card 8.
        list() moves the credits into escrow (this contract's balance), so a listed credit can
        neither be sold twice nor transferred or retired by the seller (T4-13). buy() is one
        atomic swap: TestUSD from the buyer to the seller and credits from escrow to the buyer.
@dev Both token addresses are fixed at deployment, so tests can plug in a mock or malicious
     payment token (T4-04 reentrancy, "payment failed"). Effects are written before any external
     call, and buy/cancel share Vyper's global @nonreentrant lock.
"""

from ethereum.ercs import IERC20

ONE_CREDIT: constant(uint256) = 10**18     # price is TestUSD base units per whole credit

struct Listing:
    seller: address
    amount: uint256     # credits still for sale (18 decimals)
    price: uint256      # TestUSD base units per whole credit

event Listed:
    listingId: indexed(uint256)
    seller: indexed(address)
    amount: uint256
    price: uint256

event Sold:
    listingId: indexed(uint256)
    buyer: indexed(address)
    amount: uint256
    paid: uint256

event Cancelled:
    listingId: indexed(uint256)

credit: public(IERC20)
payment: public(IERC20)
listings: public(HashMap[uint256, Listing])
nextListingId: public(uint256)      # IDs start at 1; 0 means "no listing"


@deploy
def __init__(credit: address, payment: address):
    self.credit = IERC20(credit)
    self.payment = IERC20(payment)
    self.nextListingId = 1


@external
def list(amount: uint256, price: uint256) -> uint256:
    """
    @notice Put `amount` credits up for sale at `price` TestUSD base units per credit.
            The seller must first call credit.approve(marketplace, amount); otherwise the credit
            token reverts "insufficient allowance" (or "insufficient balance").
    @return The new listing ID (1, 2, 3, ...).
    """
    assert amount > 0, "zero amount"
    listingId: uint256 = self.nextListingId
    self.nextListingId = listingId + 1
    self.listings[listingId] = Listing(seller=msg.sender, amount=amount, price=price)
    # Pull the credits into escrow; the credit token reverts with its own message on failure.
    assert extcall self.credit.transferFrom(msg.sender, self, amount)
    log Listed(listingId=listingId, seller=msg.sender, amount=amount, price=price)
    return listingId


@external
@nonreentrant
def buy(listingId: uint256, amount: uint256):
    """
    @notice Buy `amount` credits from a listing. The buyer must first approve at least
            cost = ceil(amount * price / 10**18) TestUSD for the marketplace.
    """
    assert amount > 0, "zero amount"
    listing: Listing = self.listings[listingId]        # unknown or cancelled ID: amount 0
    assert amount <= listing.amount, "not enough listed"
    # Rounded up, so the seller never loses a fraction and a non-zero buy never costs 0.
    cost: uint256 = (amount * listing.price + ONE_CREDIT - 1) // ONE_CREDIT
    self.listings[listingId].amount = listing.amount - amount     # effect before the calls
    # A standard token reverts on its own ("insufficient balance"/"insufficient allowance");
    # "payment failed" is only reached by a token that returns False.
    assert extcall self.payment.transferFrom(msg.sender, listing.seller, cost), "payment failed"
    assert extcall self.credit.transfer(msg.sender, amount)
    log Sold(listingId=listingId, buyer=msg.sender, amount=amount, paid=cost)


@external
@nonreentrant
def cancel(listingId: uint256):
    """
    @notice Return the unsold credits of a listing to its seller. Cancelling again returns 0.
    """
    seller: address = self.listings[listingId].seller
    assert msg.sender == seller, "not seller"          # unknown ID: seller is the empty address
    rest: uint256 = self.listings[listingId].amount
    self.listings[listingId].amount = 0
    assert extcall self.credit.transfer(seller, rest)
    log Cancelled(listingId=listingId)
