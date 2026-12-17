"""Validate signed statement values. Missing components never count as zero."""

from decimal import Decimal

import pandas as pd

RULES = {
    "Income statement": {
        "Gross profit": ["Revenue", "COGS"],
        "EBITDA": ["Gross profit", "Operating expenses"],
        "EBIT": ["EBITDA", "D&A"],
        "NPAT": ["EBIT", "Interest", "Tax"],
    },
    "Balance sheet": {
        "Total assets": ["Cash", "Receivables", "Inventory", "PP&E"],
        "Total liabilities": ["Payables", "Borrowings"],
    },
    "Cash flow": {
        "Net movement": [
            "Operating cash flow",
            "Investing cash flow",
            "Financing cash flow",
        ],
        "Closing cash": ["Opening cash", "Net movement"],
    },
}


def validate(
    tables: dict[str, pd.DataFrame], periods: list[tuple[str, ...]]
) -> pd.DataFrame:
    results = []

    def check(
        title: str, rule: str, year: str, actual: object, expected: object
    ) -> None:
        valid = pd.notna(actual) and pd.notna(expected)
        difference = (
            actual - expected if valid and isinstance(actual, Decimal) else None
        )
        results.append(
            {
                "Statement": title,
                "Check": rule,
                "Year": year,
                "Actual": actual,
                "Expected": expected,
                "Difference": difference,
                "Status": "Pass" if valid and actual == expected else "Fail",
            }
        )

    expected = ", ".join(periods[0])
    for period in dict.fromkeys(periods):
        check("Document", "Year columns", "", ", ".join(period), expected)

    for title, table in tables.items():
        for year in table.columns:
            amounts = table[year].to_dict()
            rules = dict(RULES[title])
            if title == "Balance sheet":
                rules["Balance sheet balances"] = ["Total liabilities", "Equity"]
            for rule, parts in rules.items():
                target = "Total assets" if rule == "Balance sheet balances" else rule
                values = [amounts.get(part) for part in parts]
                total = sum(values) if all(pd.notna(v) for v in values) else None
                check(title, rule, year, amounts.get(target), total)
            if title == "Cash flow" and "Balance sheet" in tables:
                cash = (
                    tables["Balance sheet"]
                    .get(year, pd.Series(dtype=object))
                    .get("Cash")
                )
                check(
                    title,
                    "Closing cash matches balance sheet",
                    year,
                    amounts.get("Closing cash"),
                    cash,
                )
    return pd.DataFrame(results)
