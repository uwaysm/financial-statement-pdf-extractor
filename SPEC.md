# SPEC.md: Financial Statement PDF to Excel Extractor

## Purpose
Turns PDF financial statements into structured Excel data for analysis. It extracts tables from sample PDFs offline, maps line items with varied labels to a standard chart of accounts, validates totals and checks (e.g. balance sheet balances), and writes formatted Excel output with a mapping and validation report. It demonstrates careful data extraction and validation.

Portfolio project by Uways Minty, aimed at search fund (ETA), private equity and boutique M&A analyst and intern roles.

## Stack
- Python 3.11+
- pdfplumber for text and table extraction (camelot-style table parsing; do not require Ghostscript)
- pandas
- rapidfuzz for fuzzy line-item mapping
- PyYAML for the mapping dictionary
- openpyxl for Excel output
- reportlab (or similar) to generate the fictional sample PDFs
- Streamlit for the UI
- pytest

## Repository layout
```
Pyproject.toml
.gitignore
README.md
LICENSE
AGENTS.md
SPEC.md
.github/workflows/tests.yml
Samples/
  sample_financial_statements_fy25.pdf   # text-based, with ruled tables
  sample_financial_statements_fy24.pdf   # different layout / labels
  README.md                              # states samples are fictional
Scripts/generate_samples.py
Mapping/standard_chart.yaml
Src/fs_pdf_extractor/
  __init__.py
  extract.py       # page text and table extraction
  parse.py         # numbers, negatives, years, columns
  mapping.py       # line-item mapping to standard chart
  statements.py    # assemble P&L, balance sheet, cash flow
  validate.py      # totals, subtotals, balance checks
  excel.py
  cli.py
App/streamlit_app.py
Tests/
```

## Common engineering requirements
- `pyproject.toml`: package `fs_pdf_extractor`, Python >= 3.11, dependencies, `dev` extra with pytest, console script `fs-extract`.
- `src/fs_pdf_extractor/`: package modules with type hints.
- `app/streamlit_app.py`: Streamlit UI.
- `.github/workflows/tests.yml`: on push and pull_request, Python 3.11 and 3.12 matrix, `pip install -e ".[dev]"`, `pytest`.
- `tests/`: pytest, fast, offline.
- `.gitignore` already ignores `.venv/`, caches, `exports/`.
- Minimal `README.md` already exists; keep it minimal.

## Sample data (fictional, AUD)
Generate 2 fictional PDF sets of financial statements for Australian SMEs, e.g. "Marri Grove Childcare Pty Ltd" and "Coastal Joinery & Fitout Pty Ltd", each with an income statement, balance sheet and optionally cash flow statement for 2–3 years. Vary layouts: one with ruled tables, one with whitespace-aligned columns; different label wording (e.g. "Trade and other receivables" vs "Debtors"), negatives in brackets, thousands separators, "$" signs, and note references. Optionally include a scanned-looking page is NOT required (no OCR needed). Mark each page "Sample – fictional". Commit the PDFs and the generator script.

All sample data must be clearly fictional and labelled as sample data.

## Functional requirements
1. **Extraction.** Extract text and tables per page with pdfplumber, using line-based and text-based table strategies; fall back to word positions for whitespace-aligned tables.
2. **Parsing.** Detect statement type and year columns; parse numbers incl. brackets for negatives, dashes for zero, currency symbols, thousands separators and note references.
3. **Mapping.** Map extracted labels to a standard chart (revenue, COGS, gross profit, operating expenses, EBITDA, D&A, EBIT, interest, tax, NPAT; cash, receivables, inventory, PP&E, payables, borrowings, equity, etc.) using exact, synonym and fuzzy matching; report unmapped lines and confidence.
4. **Assembly.** Build standardised statements across years.
5. **Validation.** Check subtotals (gross profit = revenue − COGS), balance sheet balances, totals tie to components, year columns consistent; produce a validation report with pass/fail and differences.
6. **Review.** Allow manual mapping overrides via a CSV/YAML file.

## Interfaces

### CLI (`fs-extract`)
```bash
Fs-extract run --pdf samples/sample_financial_statements_fy25.pdf --out exports/financials.xlsx
Fs-extract run --pdf samples/sample_financial_statements_fy24.pdf --mapping mapping/standard_chart.yaml --overrides overrides.csv --out exports/fy24.xlsx
Fs-extract batch --dir samples --out exports/all_financials.xlsx
```
Print extracted statements, unmapped lines and validation results.

### Streamlit UI (`app/streamlit_app.py`)
- Upload a PDF or choose a bundled sample.
- Show extracted raw tables per page.
- Standardised statements with mapping confidence and unmapped lines; allow overrides.
- Validation report.
- Excel download.
- Works offline.

### Excel export
Sheets: Income statement, Balance sheet, Cash flow (if present), Raw extracted lines, Mapping report (original label, mapped item, method, confidence), Validation report. Formatted headers, AUD formats, negatives in brackets, validation failures highlighted.

## Tests (pytest)
- Sample PDF generation.
- Table extraction from both layouts.
- Number parsing (brackets, dashes, symbols, note refs).
- Mapping exact, synonym and fuzzy, and unmapped reporting.
- Standardised statement assembly matches expected values for samples.
- Validation checks pass on correct samples and fail on a deliberately broken fixture.
- Overrides.
- Excel output sheets.
- CLI smoke test.

Tests must be fast and need no network.

## Acceptance criteria
- `pip install -e ".[dev]"` works and `pytest -q` passes.
- The CLI and Streamlit UI run offline on the sample data.
- - Both sample PDFs extract into standardised statements with validation results.
- Excel output includes statements, mapping report and validation report.
- CI workflow passes on GitHub Actions.
- No secrets, emails, phone numbers or 0X Technologies figures anywhere.
