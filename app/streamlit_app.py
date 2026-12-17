"""Review statement extractions offline before exporting to Excel."""

from decimal import Decimal
from pathlib import Path

import streamlit as st
import yaml
from pdfminer.pdfparser import PDFSyntaxError

from fs_pdf_extractor.excel import workbook
from fs_pdf_extractor.mapping import Chart, overrides
from fs_pdf_extractor.statements import analyse


def display_amount(value: object) -> str:
    """Use accounting brackets while preserving year comparisons."""
    if not isinstance(value, Decimal):
        return str(value)
    amount = f"${abs(value):,.2f}"
    return f"({amount})" if value < 0 else amount


SAMPLES = Path(__file__).resolve().parents[1] / "samples"
st.set_page_config(page_title="Statement review", layout="wide")
st.title("Financial statements")
st.caption(
    "Review a text-based PDF, check the figures and export an Excel workbook. All amounts in AUD."
)
with st.sidebar:
    st.header("Source document")
    upload = st.file_uploader("Upload a PDF", type="pdf")
    if upload is None:
        sample = st.selectbox(
            "Fictional sample",
            sorted(SAMPLES.glob("*.pdf"), reverse=True),
            format_func=lambda path: path.stem.replace("_", " ").title(),
        )
        data, name = sample.read_bytes(), sample.name
    else:
        data, name = upload.getvalue(), upload.name
    st.header("Manual mapping")
    st.caption("Use CSV columns label,item or YAML pairs such as Debtors: Receivables.")
    manual = st.file_uploader("Overrides", type=["csv", "yaml", "yml"])
    with st.expander("Standard chart"):
        st.text("\n".join(Chart().items))

try:
    changes = overrides(manual.name, manual.getvalue()) if manual else {}
    report = analyse(data, Chart(changes=changes))
except (ValueError, PDFSyntaxError, yaml.YAMLError) as exc:
    st.error(f"Unable to process this document. {exc}")
    st.stop()

unmapped = report.mapping[report.mapping["Method"] == "Unmapped"]
failed = report.validation[report.validation["Status"] == "Fail"]
left, middle, right, export = st.columns([1, 1, 1, 1.5])
export.download_button(
    "Download Excel workbook",
    workbook({name: report}),
    file_name=f"{Path(name).stem}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    type="primary",
)

left.metric("Extracted lines", len(report.raw))
middle.metric("Unmapped lines", len(unmapped))
right.metric("Failed checks", len(failed))
if len(failed) or len(unmapped):
    st.warning("Review the mapping and validation reports before using these figures.")
summary, mapping, checks, raw = st.tabs(
    ["Statements", "Mapping", "Validation", "Raw tables"]
)
with summary:
    for title, frame in report.statements.items():
        st.subheader(title)
        st.dataframe(
            frame.apply(lambda col: col.map(display_amount, na_action="ignore"))
        )
with mapping:
    if len(unmapped):
        st.subheader("Unmapped lines")
        st.dataframe(unmapped, hide_index=True)
    st.subheader("All mappings")
    st.dataframe(report.mapping, hide_index=True)
with checks:
    validation = report.validation.copy()
    for column in ("Actual", "Expected", "Difference"):
        validation[column] = validation[column].map(display_amount, na_action="ignore")
    st.dataframe(validation, hide_index=True)
with raw:
    for page, lines in report.raw.groupby("Page"):
        st.subheader(f"Page {page}")
        st.dataframe(lines, hide_index=True)
