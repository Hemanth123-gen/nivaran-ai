"""Privacy shield: mask personal identifiers before any text goes to a model, a trace or a log (PRD 10.2).

The masked text keeps placeholders like [PHONE_1] so the model still understands the sentence. The original values
are returned separately and never leave the server.
"""

import re
from dataclasses import dataclass, field

# Order matters: longer / more specific patterns first.
PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("CARD", re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")),
    ("AADHAAR", re.compile(r"(?<!\d)[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?!\d)")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("VEHICLE", re.compile(r"\bMH[ -]?\d{1,2}[ -]?[A-Z]{1,3}[ -]?\d{3,4}\b", re.IGNORECASE)),
]


@dataclass
class Masked:
    text: str
    found: dict[str, list[str]] = field(default_factory=dict)  # kind -> original values (stay server-side)

    @property
    def counts(self) -> dict[str, int]:
        return {k: len(v) for k, v in self.found.items()}


def mask(text: str) -> Masked:
    found: dict[str, list[str]] = {}

    def repl_for(kind: str):
        def repl(m: re.Match) -> str:
            digits = re.sub(r"\D", "", m.group(0))
            if kind == "CARD" and len(digits) == 12:  # 12 digits is an Aadhaar-like number, not a card
                return m.group(0)
            found.setdefault(kind, []).append(m.group(0))
            return f"[{kind}_{len(found[kind])}]"
        return repl

    out = text
    for kind, rx in PATTERNS:
        out = rx.sub(repl_for(kind), out)
    return Masked(out, found)
