"""Signed links for the approval email.

The email to the approver has an Approve and a Reject button. Each opens
a page on the API that says what will happen and asks to confirm, because
mail scanners open links in emails by themselves: a link that approved on
opening could approve work nobody looked at.

The link carries the work order id, the approver's email and an expiry
date, signed with APPROVAL_LINK_SECRET (HMAC-SHA256), so it can't be
changed or made up. It only works while the work order is pending review,
so it can be used once.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time

VALID_DAYS = 7


class BadLink(ValueError):
    pass


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_token(secret: str, work_order_id: str, approver: str, now: float | None = None) -> str:
    expires = int((now or time.time()) + VALID_DAYS * 86400)
    payload = f"{work_order_id}|{approver.lower()}|{expires}".encode()
    signature = hmac.new(secret.encode(), payload, hashlib.sha256).digest()
    return f"{_b64(payload)}.{_b64(signature)}"


def read_token(secret: str, token: str, now: float | None = None) -> tuple[str, str]:
    """(work_order_id, approver email), or BadLink."""
    try:
        payload_part, signature_part = token.split(".")
        payload = _unb64(payload_part)
        signature = _unb64(signature_part)
    except Exception:
        raise BadLink("This link is broken. Open the approval queue instead.") from None
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).digest()
    if not hmac.compare_digest(signature, expected):
        raise BadLink("This link is broken. Open the approval queue instead.")
    work_order_id, approver, expires = payload.decode().split("|")
    if int(expires) < (now or time.time()):
        raise BadLink("This link has expired. Open the approval queue instead.")
    return work_order_id, approver
