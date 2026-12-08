"""Mask personal data before it is written to the chat log.

Customer input is masked loosely (phone numbers may be typed with spaces, dots or dashes). Bot answers are masked
tightly (contiguous digits only) so the shop's own hotline, which the knowledge files write with spaces, stays readable.
"""
import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE_LOOSE = re.compile(r"(?<!\d)(?:\+?84|0)(?:[\s.\-]?\d){9}(?!\d)")
_PHONE_TIGHT = re.compile(r"(?<!\d)(?:\+?84|0)\d{9}(?!\d)")
_LONG_NUMBER = re.compile(r"(?<!\d)\d{12,19}(?!\d)")  # ID card / bank card numbers


def mask_pii(text: str, loose: bool = True) -> str:
    text = _EMAIL.sub("[email]", text)
    text = (_PHONE_LOOSE if loose else _PHONE_TIGHT).sub("[số điện thoại]", text)
    return _LONG_NUMBER.sub("[số dài]", text)
