"""Render coursework JSON input with python-barcode."""

from barcode import EAN13

DATA_LENGTH = 12
CODE_LENGTH = 13


def generate(payload):
    """Produce an EAN-13 SVG document from a JSON object."""
    if not isinstance(payload, dict) or set(payload) != {"ean13"}:
        raise ValueError("Expected a JSON object with only ean13")
    value = payload["ean13"]
    if not isinstance(value, str) or not value.isascii():
        raise ValueError("ean13 must be an ASCII digit string")
    if not value.isdigit() or len(value) not in (DATA_LENGTH, CODE_LENGTH):
        raise ValueError("ean13 must contain 12 or 13 digits")
    barcode = EAN13(value[:DATA_LENGTH])
    if len(value) == CODE_LENGTH and value != barcode.get_fullcode():
        raise ValueError("Invalid EAN-13 check digit")
    return barcode.render().decode("utf-8")
