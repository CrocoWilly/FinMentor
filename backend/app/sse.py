"""Server-Sent Events framing.

An SSE frame is `event: <name>` and `data: <payload>` lines followed by a blank line.
`ensure_ascii=False` keeps Traditional-Chinese characters readable on the wire instead of
being escaped to \\uXXXX.
"""

import json


def format_sse(event: str, data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"
