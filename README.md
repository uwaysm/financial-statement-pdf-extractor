# Financial Statement PDF to Excel Extractor

Extracts fictional financial statements offline, maps line items to a standard chart, validates the figures and exports formatted Excel workbooks.

With Python 3.11 or newer, run from the repository root.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q
fs-extract run --pdf samples/sample_financial_statements_fy25.pdf --out exports/financials.xlsx
fs-extract batch --dir samples --out exports/all_financials.xlsx
streamlit run app/streamlit_app.py
```

For manual mappings, add `--overrides overrides.csv` with columns `label,item` or use a YAML file with entries such as `Debtors: Receivables`.
