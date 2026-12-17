"""Create an AUD workbook with an audit trail for each input."""

from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .statements import Report

AUD = '"AUD $"#,##0.00;[Red]("AUD $"#,##0.00);"-"'


def workbook(reports: dict[str, Report]) -> bytes:
    book = Workbook()
    book.remove(book.active)
    for i, (filename, report) in enumerate(reports.items(), 1):
        for title, frame in report.sheets().items():
            prefix = f"{i} " if len(reports) > 1 else ""
            sheet = book.create_sheet(prefix + title)
            if prefix:
                frame = frame.assign(Source=filename)
            sheet.append(list(frame.columns))
            for row in frame.itertuples(index=False, name=None):
                sheet.append([None if pd.isna(value) else value for value in row])
                failed = (
                    title == "Validation report"
                    and row[frame.columns.get_loc("Status")] == "Fail"
                )
                for cell in sheet[sheet.max_row]:
                    if cell.data_type == "f":
                        cell.data_type = "s"
                    header = frame.columns[cell.column - 1]
                    if header.isdigit() or header in {
                        "Actual",
                        "Expected",
                        "Difference",
                    }:
                        cell.number_format = AUD
                    if failed:
                        cell.fill = PatternFill("solid", fgColor="FFCFCA")
            for cell in sheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="153C49")
                letter = get_column_letter(cell.column)
                width = max(len(str(c.value)) for c in sheet[letter])
                sheet.column_dimensions[letter].width = min(60, max(23, width + 4))
            sheet.freeze_panes = "B2"
            sheet.auto_filter.ref = sheet.dimensions
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()
