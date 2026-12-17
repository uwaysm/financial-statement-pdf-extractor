"""Generate deterministic, text-based sample statements in AUD."""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
# Expenses are signed contributions. Each tuple holds two alternative labels.
PAGES = {
    "Income statement": [
        ("Revenue", "Sales", 1200000),
        ("COGS", "Cost of sales", -500000),
        ("Gross profit", "Gross margin", 700000),
        ("Operating expenses", "Overheads", -300000),
        ("EBITDA", "EBITDA", 400000),
        ("D&A", "Depreciation and amortisation", -50000),
        ("EBIT", "Operating profit", 350000),
        ("Interest", "Finance costs", -30000),
        ("Tax", "Income tax expense", -80000),
        ("NPAT", "Net profit after tax", 240000),
    ],
    "Balance sheet": [
        ("Cash", "Cash and cash equivalents", 180000),
        ("Trade and other receivables", "Debtors", 120000),
        ("Inventory", "Stock", 100000),
        ("PP&E", "Property, plant and equipment", 600000),
        ("Total assets", "Total assets", 1000000),
        ("Payables", "Creditors", 80000),
        ("Borrowings", "Loans", 320000),
        ("Total liabilities", "Total liabilities", 400000),
        ("Equity", "Net assets", 600000),
    ],
    "Cash flow": [
        ("Operating cash flow", "Operating activities", 200000),
        ("Investing cash flow", "Investing activities", -100000),
        ("Financing cash flow", "Financing activities", -64000),
        ("Net movement", "Net change in cash", 36000),
        ("Opening cash", "Opening balance", 144000),
        ("Closing cash", "Closing balance", 180000),
    ],
}


def amount(value: int) -> str:
    return f"(${-value:,})" if value < 0 else f"${value:,}"


def generate(directory: Path = SAMPLES) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    companies = ["Marri Grove Childcare Pty Ltd", "Coastal Joinery & Fitout Pty Ltd"]
    for index, company in enumerate(companies):
        year = 2025 - index
        path = directory / f"sample_financial_statements_fy{year % 100}.pdf"
        pdf = Canvas(str(path), pagesize=A4, invariant=1)
        pdf.setTitle(f"{company} | Sample – fictional")
        for title, lines in PAGES.items():
            pdf.setFillColorRGB(0.05, 0.21, 0.29)
            pdf.setFont("Helvetica-Bold", 17)
            pdf.drawString(48, 770, company)
            pdf.setFont("Helvetica", 13)
            pdf.drawString(48, 740, f"{title}   /   Year ended 30 June {year}")
            pdf.setFont("Helvetica", 10)
            pdf.drawString(48, 60, "Sample – fictional")
            pdf.drawRightString(544, 60, f"AUD     /     {pdf.getPageNumber()}")
            pdf.setFillColorRGB(0.88, 0.95, 0.94)
            pdf.rect(42, 675, 510, 28, fill=1, stroke=0)
            pdf.setFillColorRGB(0.05, 0.21, 0.29)
            if not index:
                pdf.setStrokeColorRGB(0.65, 0.72, 0.75)
                for x in (42, 276, 340, 446, 552):
                    pdf.line(x, 703, x, 675 - 28 * len(lines))
                for i in range(len(lines) + 2):
                    pdf.line(42, 703 - 28 * i, 552, 703 - 28 * i)
            rows = [("Item (AUD)", "Note", str(year), str(year - 1))]
            for n, line in enumerate(lines, 1):
                value = line[2] // (index + 1)
                rows.append(
                    (line[index], str(n), amount(value), amount(value * 4 // 5))
                )
            for i, (label, note, current, prior) in enumerate(rows):
                pdf.setFont("Helvetica" if i else "Helvetica-Bold", 11)
                y = 685 - 28 * i
                pdf.drawString(50, y, label)
                pdf.drawString(290, y, note)
                pdf.drawRightString(438, y, current)
                pdf.drawRightString(544, y, prior)
            pdf.showPage()
        pdf.save()


if __name__ == "__main__":
    generate()
