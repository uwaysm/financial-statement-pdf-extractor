"""Offline checks on fictional financial documents."""

import runpy
import subprocess
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pdfplumber
import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from fs_pdf_extractor.excel import workbook
from fs_pdf_extractor.extract import extract, parse_rows, positioned
from fs_pdf_extractor.mapping import Chart, overrides
from fs_pdf_extractor.parse import clean_label, number, statement, year
from fs_pdf_extractor.statements import analyse, assemble

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
FY25 = SAMPLES / "sample_financial_statements_fy25.pdf"
FY24 = SAMPLES / "sample_financial_statements_fy24.pdf"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("(AUD $1,234.50)", "-1234.50"),
        ("$0", "0"),
        ("A$125", "125"),
        ("−300", "-300"),
        ("-", "0"),
        ("–", "0"),
        ("—", "0"),
    ],
)
def test_numbers(text: str, expected: str) -> None:
    assert number(text) == Decimal(expected)


@pytest.mark.parametrize("text", ["", "1,23", "abc", "(10"])
def test_invalid_numbers(text: str) -> None:
    with pytest.raises(ValueError):
        number(text)


def test_headers_and_notes() -> None:
    assert statement("Profit and loss") == "Income statement"
    assert statement("Statement of financial position") == "Balance sheet"
    assert statement("Statement of cash flows") == "Cash flow"
    assert year("FY 2025") == "2025"
    assert year("Note 3") is None
    for label in ("Cash [2]", "Cash (3)", "Cash (Note 5a)"):
        assert clean_label(label) == "Cash"
    with pytest.raises(ValueError, match="Duplicate"):
        parse_rows([["Item", "2024", "2024"]], 1, "Cash flow")


def test_matching() -> None:
    chart = Chart()
    assert chart.match("cash") == ("Cash", "Exact", 100)
    assert chart.match("Debtors") == ("Receivables", "Synonym", 100)
    item, how, score = chart.match("Receivabless")
    assert (item, how) == ("Receivables", "Fuzzy") and 88 <= score < 100
    assert chart.match("Unrelated") == (None, "Unmapped", 0)


@pytest.mark.parametrize(
    "name, data",
    [
        ("map.csv", b"label,item\nSales,Cash\n"),
        ("map.yaml", b"Sales: Cash"),
    ],
)
def test_override(name: str, data: bytes) -> None:
    chart = Chart(changes=overrides(name, data))
    assert chart.match("Sales") == ("Cash", "Override", 100)
    with pytest.raises(ValueError):
        Chart(changes={"Sales": "Invalid"})


def test_generation(tmp_path: Path) -> None:
    script = ROOT / "scripts/generate_samples.py"
    runpy.run_path(str(script))["generate"](tmp_path)
    for sample in (FY24, FY25):
        with pdfplumber.open(tmp_path / sample.name) as pdf:
            assert len(pdf.pages) == 3
            assert all("fictional" in p.extract_text() for p in pdf.pages)


def test_positions() -> None:
    with pdfplumber.open(FY24) as pdf:
        lines = parse_rows(positioned(pdf.pages[0]), 1, "Income statement")
        assert lines[0].values == {"2024": 600000, "2023": 480000}
        assert lines[0].note == "1"


@pytest.mark.parametrize("path, current, factor", [(FY24, 2024, 2), (FY25, 2025, 1)])
def test_samples(path: Path, current: int, factor: int) -> None:
    report = analyse(path.read_bytes(), Chart())
    assert len(report.raw) == 25
    assert report.mapping["Mapped item"].notna().all()
    assert report.validation["Status"].eq("Pass").all(), report.validation.to_string()
    income = report.statements["Income statement"]
    assert income.loc["NPAT", str(current)] == 240000 // factor
    assert income.loc["Gross profit", str(current - 1)] == 560000 // factor
    assert (
        report.statements["Balance sheet"].loc["Equity", str(current)]
        == 600000 // factor
    )
    assert (
        report.statements["Cash flow"].loc["Net movement", str(current)]
        == 36000 // factor
    )
    book = load_workbook(BytesIO(workbook({path.name: report})))
    assert book.sheetnames == [
        "Income statement",
        "Balance sheet",
        "Cash flow",
        "Raw extracted lines",
        "Mapping report",
        "Validation report",
    ]
    c = book["Income statement"]["B3"]
    assert (
        c.value == -500000 // factor
        and "AUD" in c.number_format
        and "(" in c.number_format
    )


@pytest.mark.parametrize(
    "index, rule",
    [
        (0, "Gross profit"),
        (3, "EBITDA"),
        (5, "EBIT"),
        (8, "NPAT"),
        (11, "Total assets"),
        (15, "Total liabilities"),
        (18, "Balance sheet balances"),
        (19, "Net movement"),
        (23, "Closing cash"),
        (10, "Closing cash matches balance sheet"),
    ],
)
def test_discrepancies(index: int, rule: str) -> None:
    lines = extract(FY25.read_bytes())
    lines[index].values["2025"] += 1
    report = assemble(lines, Chart())
    checks = report.validation
    failure = checks[(checks["Check"] == rule) & (checks["Year"] == "2025")]
    assert failure["Status"].item() == "Fail"
    assert abs(failure["Difference"].item()) == 1
    sheet = load_workbook(BytesIO(workbook({"sample": report})))["Validation report"]
    assert sheet.cell(int(failure.index[0]) + 2, 1).fill.fill_type == "solid"


def test_unmapped_and_year_mismatch() -> None:
    lines = extract(FY25.read_bytes())
    lines[0].original = "Unknown"
    lines[1].values["2023"] = lines[1].values.pop("2024")
    report = assemble(lines, Chart())
    assert report.mapping.iloc[0]["Method"] == "Unmapped"
    failures = report.validation.loc[report.validation["Status"] == "Fail", "Check"]
    assert {"Year columns", "Gross profit"} <= set(failures)


@pytest.mark.parametrize(
    "args, count",
    [
        (["run", "--pdf", str(FY25)], 6),
        (["batch", "--dir", str(SAMPLES)], 12),
    ],
)
def test_cli(args: list[str], count: int, tmp_path: Path) -> None:
    output = tmp_path / "financials.xlsx"
    result = subprocess.run(
        ["fs-extract", *args, "--out", str(output)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "Unmapped lines" in result.stdout and "Gross profit" in result.stdout
    assert len(load_workbook(output).sheetnames) == count


def test_app() -> None:
    app = AppTest.from_file(str(ROOT / "app/streamlit_app.py")).run(timeout=15)
    assert not app.exception and not app.error
    assert [m.value for m in app.metric] == ["25", "0", "0"]
    assert app.dataframe[0].value.loc["COGS", "2025"] == "($500,000.00)"
    app.selectbox[0].select_index(1).run()
    assert not app.exception and not app.error
    assert app.dataframe[0].value.loc["Revenue", "2024"] == "$600,000.00"


def test_unsigned_costs_and_multiple_components() -> None:
    lines = extract(FY25.read_bytes())
    for line in lines:
        if line.original in {"COGS", "Operating expenses", "D&A", "Interest", "Tax"}:
            line.values = {year: abs(value) for year, value in line.values.items()}
    report = assemble(lines, Chart())
    assert report.validation["Status"].eq("Pass").all()
    lines[0].original = "Sales"
    report = assemble(lines + [lines[0]], Chart())
    assert report.statements["Income statement"].loc["Revenue", "2025"] == 2400000


def test_three_years_and_original_cell_text() -> None:
    rows = [
        ["Item", "Notes", "FY 2025", "2024", "2023"],
        ["Sales", "1", "$20,000", "—", "($123)"],
    ]
    report = assemble(parse_rows(rows, 1, "Income statement"), Chart())
    assert report.raw.iloc[0]["2023"] == "($123)"
    assert report.statements["Income statement"].loc["Revenue"].tolist() == [
        20000,
        0,
        -123,
    ]
    assert "Cash flow" not in report.sheets()


def test_override_from_cli(tmp_path: Path) -> None:
    changes = tmp_path / "changes.csv"
    changes.write_text("label,item\nDebtors,Inventory\n")
    output = tmp_path / "review.xlsx"
    subprocess.run(
        [
            "fs-extract",
            "run",
            "--pdf",
            str(FY24),
            "--mapping",
            str(ROOT / "mapping/standard_chart.yaml"),
            "--overrides",
            str(changes),
            "--out",
            str(output),
        ],
        check=True,
    )
    book = load_workbook(output)
    assert any(
        row[2:5] == ("Debtors", "Inventory", "Override")
        for row in book["Mapping report"].values
    )
    assert any(row[-1] == "Fail" for row in book["Validation report"].values)


def test_labels_exported_as_text() -> None:
    lines = extract(FY25.read_bytes())
    lines[0].original = "=1+1"
    report = assemble(lines, Chart())
    book = load_workbook(BytesIO(workbook({"sample": report})))
    for title in ["Raw extracted lines", "Mapping report"]:
        assert book[title]["C2"].data_type == "s"
