"""Assemble each document independently to keep different companies separate."""

from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from .extract import Line, extract
from .mapping import Chart
from .parse import clean_label
from .validate import validate


@dataclass
class Report:
    statements: dict[str, pd.DataFrame]
    raw: pd.DataFrame
    mapping: pd.DataFrame
    validation: pd.DataFrame

    def sheets(self) -> dict[str, pd.DataFrame]:
        return {
            **{name: frame.reset_index() for name, frame in self.statements.items()},
            "Raw extracted lines": self.raw,
            "Mapping report": self.mapping,
            "Validation report": self.validation,
        }


def assemble(lines: list[Line], chart: Chart) -> Report:
    raw, matches, periods = [], [], []
    totals: dict[str, dict[str, dict[str, Decimal]]] = {}
    for line in lines:
        info = {
            "Page": line.page,
            "Statement": line.statement,
            "Original label": line.original,
        }
        raw.append({**info, "Note": line.note, **line.source})
        periods.append(tuple(line.values))
        item, method, score = chart.match(clean_label(line.original))
        matches.append(
            {**info, "Mapped item": item, "Method": method, "Confidence (%)": score}
        )
        table = totals.setdefault(line.statement, {})
        if item:
            row = table.setdefault(item, {})
            for year, value in line.values.items():
                # Some income statements show expenses as unsigned deductions.
                if line.statement == "Income statement" and item in {
                    "COGS",
                    "Operating expenses",
                    "D&A",
                    "Interest",
                    "Tax",
                }:
                    value = -abs(value)
                row[year] = row.get(year, Decimal(0)) + value
    years = list(dict.fromkeys(y for period in periods for y in period))
    tables = {}
    for name, items in totals.items():
        order = [item for item in chart.items if item in items]
        tables[name] = (
            pd.DataFrame.from_dict(items, orient="index")
            .reindex(index=order, columns=years)
            .rename_axis("Item")
        )
    return Report(
        tables, pd.DataFrame(raw), pd.DataFrame(matches), validate(tables, periods)
    )


def analyse(data: bytes, chart: Chart) -> Report:
    return assemble(extract(data), chart)
