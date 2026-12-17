"""Recognise headings and parse Australian financial amounts."""

import re
from decimal import Decimal


def statement(text: str) -> str:
    patterns = [
        ("Cash flow", r"cash flows?"),
        ("Balance sheet", r"balance sheet|financial position"),
        ("Income statement", r"income statement|profit (?:and|&) loss|p&l"),
    ]
    for line in text.splitlines():
        for title, pattern in patterns:
            if re.search(pattern, line, re.IGNORECASE):
                return title
    raise ValueError("Unrecognised statement heading")


def year(cell: str) -> str | None:
    match = re.fullmatch(r"(?:FY\s*)?((?:19|20)\d{2})", cell.strip(), re.IGNORECASE)
    return match[1] if match else None


def number(cell: str) -> Decimal:
    value = re.sub(r"AUD|A?\$|\s", "", cell.upper()).replace("−", "-")
    if value in {"-", "–", "—"}:
        return Decimal(0)
    if value.startswith("(") and value.endswith(")"):
        value = "-" + value[1:-1]
    if not re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", value):
        raise ValueError(f"Invalid financial amount {cell!r}")
    return Decimal(value.replace(",", ""))


def clean_label(label: str) -> str:
    return re.sub(
        r"\s*(?:\(?note\s*\d+[a-z]?\)?|\[\d+\]|\(\d+\))$",
        "",
        label.strip(),
        flags=re.IGNORECASE,
    ).strip()
