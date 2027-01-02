import math
import re
from collections import Counter

PATTERNS = {
    "aws_access_key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "slack_token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    "google_api_key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    "private_key": re.compile(
        r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY(?: BLOCK)?-----[\s\S]*?"
        r"(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)"
    ),
}
GENERIC = re.compile(
    r"""\b[A-Za-z0-9_]*(?:api[_-]?key|secret|token|passwd|password)[A-Za-z0-9_]*\s*[:=]\s*['"]([A-Za-z0-9_\-/+=]{16,})['"]""",
    re.IGNORECASE,
)


def _entropy(s: str) -> float:
    counts = Counter(s)
    return -sum(c / len(s) * math.log2(c / len(s)) for c in counts.values())


def redact(text: str) -> tuple[str, list[str]]:
    """Replace secrets with [REDACTED:kind], keeping the line count so citations still line up."""
    found: list[str] = []

    def whole(kind):
        def repl(m):
            found.append(kind)
            return f"[REDACTED:{kind}]" + "\n" * m.group(0).count("\n")

        return repl

    for kind, rx in PATTERNS.items():
        text = rx.sub(whole(kind), text)

    def generic(m):
        if _entropy(m.group(1)) < 3.5:  # placeholders like "xxxxxxxx" or "your-key-here" are not secrets
            return m.group(0)
        found.append("generic_assignment")
        return m.group(0).replace(m.group(1), "[REDACTED:generic]")

    return GENERIC.sub(generic, text), found
