"""Read ruled or whitespace-aligned financial tables."""

from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO

import pdfplumber
from pdfplumber.page import Page
from pdfplumber.utils import cluster_objects

from .parse import clean_label, number, statement, year


@dataclass
class Line:
    page: int
    statement: str
    original: str
    note: str
    values: dict[str, Decimal]
    source: dict[str, str]


def positioned(page: Page) -> list[list[str]]:
    """Use the right edges of year headings to locate amount columns."""
    rows = []
    edges = []
    note_x = None
    for words in cluster_objects(page.extract_words(), "top", 3):
        words.sort(key=lambda w: w["x0"])
        if not edges:
            headings = [w for w in words if year(w["text"])]
            if len(headings) < 2:
                continue
            edges = [w["x1"] for w in headings]
            note_x = next(
                (w["x0"] for w in words if w["text"].lower() in {"note", "notes"}), None
            )
            rows.append(["Item", "Note", *(w["text"] for w in headings)])
            continue
        cells = ["", ""] + [""] * len(edges)
        for word in words:
            x = word["x1"]
            if x < edges[0] - (edges[1] - edges[0]) * 0.8:
                col = int(note_x is not None and word["x0"] >= note_x - 4)
            else:
                col = 2 + min(range(len(edges)), key=lambda i: abs(edges[i] - x))
            cells[col] = (cells[col] + " " + word["text"]).strip()
        if cells[0] and sum(bool(cell) for cell in cells[2:]) >= 2:
            rows.append(cells)
    return rows


def parse_rows(rows: list[list[str]], page: int, title: str) -> list[Line]:
    columns = {}
    note = None
    lines = []
    for row in rows:
        cells = [(s or "").strip() for s in row]
        if not columns:
            years = {i: y for i, s in enumerate(cells) if (y := year(s))}
            if len(years) >= 2:
                columns = years
                if len(set(years.values())) != len(years):
                    raise ValueError("Duplicate year column")
                note = next(
                    (i for i, s in enumerate(cells) if s.lower() in {"note", "notes"}),
                    None,
                )
            continue
        if len(cells) <= max(columns) or not any(cells[i] for i in columns):
            continue
        label = " ".join(
            s for i, s in enumerate(cells[: min(columns)]) if i != note and s
        )
        if not clean_label(label):
            continue
        source = {y: cells[i] for i, y in columns.items()}
        amounts = {y: number(value) for y, value in source.items()}
        lines.append(
            Line(
                page,
                title,
                label,
                cells[note] if note is not None else "",
                amounts,
                source,
            )
        )
    return lines


def read_page(page: Page) -> list[Line]:
    title = statement(page.extract_text())
    errors = []
    for mode in ("lines", "text", "words"):
        if mode == "words":
            tables = [positioned(page)]
        else:
            tables = page.extract_tables(
                {"vertical_strategy": mode, "horizontal_strategy": mode}
            )
        try:
            lines = [
                line
                for table in tables
                for line in parse_rows(table, page.page_number, title)
            ]
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if lines:
            return lines
    reason = errors[0] if errors else "No readable table with year headings"
    raise ValueError(f"Page {page.page_number}: {reason}")


def extract(data: bytes) -> list[Line]:
    with pdfplumber.open(BytesIO(data)) as pdf:
        lines = [line for page in pdf.pages for line in read_page(page)]
    if not lines:
        raise ValueError("No statement pages found")
    return lines
