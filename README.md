# Financial Statement PDF to Excel Extractor

<!-- INLINE VIDEO URL -->

[![Preview of the Financial Statement PDF to Excel Extractor dashboard](docs/media/demo-preview.gif)](docs/media/demo.mp4)

[▶ Watch the full demo with narration and captions (MP4, 1 min 18 sec)](docs/media/demo.mp4)

*Turn a seller's PDF accounts into an Excel workbook and see how sales, profit and cash flow have changed from year to year.*

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-245777)
[![MIT licence](https://img.shields.io/badge/licence-MIT-00786e)](LICENSE)
[![Tests](https://github.com/uwaysm/financial-statement-pdf-extractor/actions/workflows/tests.yml/badge.svg)](https://github.com/uwaysm/financial-statement-pdf-extractor/actions/workflows/tests.yml)

## What it does

When a business owner sends their accounts as a PDF, a buyer often wants to know two things. Are sales growing, and is that growth bringing in more cash? This tool reads the tables in a text-based PDF and puts the years side by side. It gives the same name to items that different businesses describe differently, checks that the totals add up and flags anything it can't match. You can review the figures against the seller's wording and download the statements and checks in one Excel workbook.

## Why it matters

- **Gets the first review under way.** A deal team can compare sales, profit and cash flow without retyping each line into Excel.
- **Makes businesses easier to compare.** One seller's "Sales" and another's "Revenue" both appear under "Revenue".
- **Highlights questions for the seller.** If the closing cash figure differs from the cash on the balance sheet, the report shows the gap for that year.
- **Easy to check.** A colleague can follow a figure back to the page, label and note number in the original accounts.

## Screenshots

**The dashboard shows two years of accounts side by side, with all 25 lines matched and no failed checks.**

![Financial statements dashboard showing the 2025 and 2024 income statement, the start of the balance sheet and the Excel download button](docs/img/dashboard.png)

**The raw tables keep the seller's wording and note numbers together on each page.**

![Raw tables showing the income statement on page 1 and the balance sheet on page 2, with original labels, notes and amounts for both years](docs/img/tables.png)

**The mapping report shows how "Trade and other receivables" became "Receivables".**

![Mapping table showing original and standard account names, with a 100% confidence score for the receivables synonym match](docs/img/detail.png)

**The balance sheet balances in both years, with no difference between total assets and the sum of liabilities and equity.**

![Validation report showing passing balance sheet checks at A$1,000,000 for 2025 and A$800,000 for 2024](docs/img/validation.png)

## Results at a glance

Both years come from the [FY25 sample accounts](samples/sample_financial_statements_fy25.pdf) of **Marri Grove Childcare Pty Ltd, a fictional Australian business**. All amounts are in Australian dollars.

| Year ended 30 June | 2024 | 2025 |
| --- | ---: | ---: |
| Revenue | A$960,000 | A$1,200,000 |
| Gross profit | A$560,000 | A$700,000 |
| Net profit after tax | A$192,000 | A$240,000 |
| Cash from operations | A$160,000 | A$200,000 |
| Cash at year end | A$144,000 | A$180,000 |
| Total assets | A$800,000 | A$1,000,000 |
| Total liabilities | A$320,000 | A$400,000 |
| Equity | A$480,000 | A$600,000 |

Revenue grew by 25% and the business generated A$40,000 more cash from operations. All 25 lines matched a standard account and all 21 checks passed.

*The sample business and all its figures are fictional and for demonstration only.*

## Key features

- **Read PDF tables** with ruled lines or columns aligned by spacing.
- **Compare years side by side** in the income statement, balance sheet and cash flow statement.
- **Review account names** with the original wording, the suggested match and a confidence score. Supply your own matches where needed.
- **Check the figures** with a pass or fail for each calculation and the difference between reported and expected amounts.
- **Export to Excel** with the original lines, account matches and checks alongside the statements.
- **Works offline** with no accounts, API keys or paid services.

---

## For developers

### Quickstart

Python 3.11 or newer. Run these commands from the repository root.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q
fs-extract run --pdf samples/sample_financial_statements_fy25.pdf --out exports/financials.xlsx
streamlit run app/streamlit_app.py
```

### Command line

```bash
fs-extract run --pdf samples/sample_financial_statements_fy25.pdf --out exports/financials.xlsx
fs-extract batch --dir samples --out exports/all_financials.xlsx
```

The CLI prints the standardised statements, unmatched lines and validation results for each PDF and writes one workbook. Both commands accept `--mapping` for a custom chart of accounts and `--overrides` for manual matches.

### Inputs and sample data

Use a text-based PDF with a recognised statement heading and a table on each page. Tables need a label column and at least two distinct year headings such as `2025` and `2024`. A note column is optional. Scanned images aren't supported.

- [Marri Grove Childcare Pty Ltd](samples/sample_financial_statements_fy25.pdf) uses ruled tables for 2025 and 2024.
- [Coastal Joinery & Fitout Pty Ltd](samples/sample_financial_statements_fy24.pdf) uses spacing to align columns for 2024 and 2023 and labels revenue as "Sales".

Both businesses are fictional. Run `python scripts/generate_samples.py` to regenerate the PDFs offline.

[`mapping/standard_chart.yaml`](mapping/standard_chart.yaml) lists standard account names and their synonyms. For overrides, supply a CSV with `label,item` headings or a YAML file with pairs such as `Debtors: Receivables`. Each target must be an item in the chart.

### Extraction and validation conventions

- The extractor tries ruled lines, then text alignment, then word positions relative to the year headings.
- Brackets indicate negative amounts and dashes mean zero. The income statement treats cost of goods sold, operating expenses, depreciation and amortisation, interest and tax as deductions.
- Manual overrides take priority over exact names and synonyms. Other labels need a RapidFuzz similarity score of at least 88 out of 100 to match.
- Lines matched to the same item within a statement are added together by year. Unmatched lines stay in the raw data and mapping report.
- Checks cover year columns, subtotals, assets against liabilities plus equity, cash movements and closing cash against the balance sheet. A missing component fails the relevant check.

### Excel export

The FY25 workbook has six sheets called Income statement, Balance sheet, Cash flow, Raw extracted lines, Mapping report and Validation report. Statement sheets depend on the tables present in the PDF. With multiple PDFs, each document gets its own numbered set of sheets and a `Source` column with the filename.

### Project layout

```
src/fs_pdf_extractor/   extract, parse, mapping, statements, validate, excel, cli
app/                    Streamlit dashboard
samples/                fictional financial statements
mapping/                standard chart of accounts and synonyms
scripts/                sample generator, demo recorder and screenshot capture
tests/                  pytest suite
```

### Tests and CI

```bash
pytest -q
```

The 41 offline tests cover sample generation, both PDF layouts, number parsing, account matching, overrides, statement assembly, validation, Excel export, the CLI, the dashboard and the demo. Three demo tests skip if Playwright is unavailable. GitHub Actions runs the suite on Python 3.11 and 3.12 on pushes and pull requests.

### Demo video

`python scripts/record_demo.py` records the narrated walkthrough to `docs/media/demo.mp4` and `docs/media/demo-preview.gif`. It uses the packages in [`scripts/requirements-demo.txt`](scripts/requirements-demo.txt), Chromium, FFmpeg and Piper with a local voice model (`--voice path/to/model.onnx`). `python scripts/capture_screenshots.py <app-url>` refreshes the screenshots from a running dashboard.

## Licence

[MIT licence](LICENSE) © 2026 Uways Minty · [Project on GitHub](https://github.com/uwaysm/financial-statement-pdf-extractor)
