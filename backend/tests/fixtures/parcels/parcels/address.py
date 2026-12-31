import re

POSTCODES = {
    "NL": re.compile(r"^\d{4} ?[A-Z]{2}$"),
    "DE": re.compile(r"^\d{5}$"),
}


def check_postcode(country: str, postcode: str) -> bool:
    pattern = POSTCODES.get(country)
    return True if pattern is None else bool(pattern.match(postcode.upper()))


def normalize_name(name: str) -> str:
    return " ".join(part.capitalize() for part in name.split())
