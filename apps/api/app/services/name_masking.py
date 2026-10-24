"""Public owner-name masking (ADR-0010). Applied server-side only.

MASKED (PR1 default): each whitespace token is split on ``-`` and ``'`` (the
separators are kept); every sub-token keeps its first grapheme and the rest of
its graphemes become ``*``. A one-grapheme sub-token is shown unchanged.

    "Mohamed Osman Kamara" -> "M****** O**** K*****"
    "Abu-Bakarr Sesay"     -> "A**-B***** S****"

FIXED: every token becomes its first grapheme plus ``***`` (hides length).
HIDDEN: no name at all. FULL is refused by configuration in PR1.

Graphemes are approximated with the standard library: a base character plus
any following combining marks, variation selectors and zero-width-joiner
sequences. That covers the synthetic PR1 data and common Latin/Arabic-script
names; full UAX #29 segmentation is a documented limitation.
LEGAL VALIDATION REQUIRED: the public disclosure level itself.
"""

from __future__ import annotations

import re
import unicodedata

from app.core.config import OwnerNameDisclosure

_ZWJ = "\u200d"
_SEPARATORS = re.compile(r"([-'])")


def _is_extender(char: str) -> bool:
    return (
        unicodedata.combining(char) != 0
        or unicodedata.category(char) in ("Mn", "Me", "Mc")
        or 0xFE00 <= ord(char) <= 0xFE0F
        or char == _ZWJ
    )


def graphemes(text: str) -> list[str]:
    clusters: list[str] = []
    joining = False
    for char in unicodedata.normalize("NFC", text):
        if clusters and (joining or _is_extender(char)):
            clusters[-1] += char
            joining = char == _ZWJ
        else:
            clusters.append(char)
            joining = False
    return clusters


def _mask_part(part: str) -> str:
    clusters = graphemes(part)
    if len(clusters) <= 1:
        return part
    return clusters[0] + "*" * (len(clusters) - 1)


def _mask_token(token: str) -> str:
    return "".join(
        piece if _SEPARATORS.fullmatch(piece) else _mask_part(piece)
        for piece in _SEPARATORS.split(token)
        if piece != ""
    )


def mask_name(name: str, mode: OwnerNameDisclosure = OwnerNameDisclosure.MASKED) -> str | None:
    """Masked public form of `name`, or None when the policy hides names."""
    tokens = name.split()
    if mode is OwnerNameDisclosure.HIDDEN or not tokens:
        return None
    if mode is OwnerNameDisclosure.FIXED:
        return " ".join(graphemes(token)[0] + "***" for token in tokens)
    if mode is OwnerNameDisclosure.FULL:  # pragma: no cover - refused by Settings in PR1
        raise ValueError("FULL public owner-name disclosure is not permitted in PR1")
    return " ".join(_mask_token(token) for token in tokens)
