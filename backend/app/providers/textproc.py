"""Traditional-Chinese post-processing (ADR-0008).

Real Qwen output drifts into Simplified mid-response and the system prompt cannot fully
suppress it, so every model chunk is converted with OpenCC s2twp (Simplified -> Traditional
incl. Taiwanese phrasing). Conversion is deterministic, lossless on already-Traditional
text, and fast (table lookup), so applying it per-chunk does not break streaming.
"""

import opencc

_converter = opencc.OpenCC("s2twp")


def to_traditional(text: str) -> str:
    return _converter.convert(text)
