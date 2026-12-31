"""Price of a parcel."""

from decimal import ROUND_HALF_UP, Decimal


def volumetric_weight(length_cm: int, width_cm: int, height_cm: int) -> Decimal:
    """Large light parcels are billed by the space they take up."""
    return Decimal(length_cm * width_cm * height_cm) / VOLUME_DIVISOR


def quote(weight_kg: Decimal, size: tuple[int, int, int], express: bool = False) -> Decimal:
    billed = max(weight_kg, volumetric_weight(*size))
    price = BASE_FEE + billed * PRICE_PER_KG
    if express:
        price *= EXPRESS_FACTOR
    return price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


VOLUME_DIVISOR = 5000
BASE_FEE = Decimal("3.50")
PRICE_PER_KG = Decimal("1.20")
EXPRESS_FACTOR = Decimal("1.75")
