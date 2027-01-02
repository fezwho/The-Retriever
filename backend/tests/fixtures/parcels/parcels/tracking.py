import secrets

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no I, O, 0 or 1: people read these codes aloud


class InvalidTransition(Exception):
    pass


ALLOWED = {
    "created": {"collected", "cancelled"},
    "collected": {"in_transit"},
    "in_transit": {"delivered", "returned"},
}


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(10))


def advance(current: str, target: str) -> str:
    """Moves a parcel to its next state."""
    if target not in ALLOWED.get(current, set()):
        raise InvalidTransition(f"{current} -> {target}")
    return target
