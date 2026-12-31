from decimal import Decimal

from parcels.rates import quote


def check_express_costs_more():
    size = (10, 10, 10)
    assert quote(Decimal(2), size, express=True) > quote(Decimal(2), size)
