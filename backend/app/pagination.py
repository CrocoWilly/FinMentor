"""Cursor pagination for lists ordered by (updated_at DESC, id DESC).

A cursor points at "the last row you saw" — the next page is everything ordered strictly
after it. Unlike offset pagination, inserts and deletes between page fetches never cause a
row to be skipped or shown twice, because the position is a value, not a count. The cursor
is an opaque base64 blob so clients treat it as a token, not something to construct.
"""

import base64
import binascii
import json
import uuid
from datetime import datetime

from app.errors import ValidationError

Cursor = tuple[datetime, uuid.UUID]


def encode_cursor(updated_at: datetime, id: uuid.UUID) -> str:
    raw = json.dumps({"u": updated_at.isoformat(), "i": str(id)})
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> Cursor:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        data = json.loads(raw)
        return datetime.fromisoformat(data["u"]), uuid.UUID(data["i"])
    except (ValueError, KeyError, binascii.Error) as exc:
        raise ValidationError("Invalid pagination cursor.") from exc
