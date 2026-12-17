"""Keep the narrated figures and camera positions tied to the fictional FY25 report."""

import json
from pathlib import Path
from types import ModuleType

import pytest

from fs_pdf_extractor.excel import workbook
from fs_pdf_extractor.mapping import Chart
from fs_pdf_extractor.statements import analyse

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples/sample_financial_statements_fy25.pdf"
SCENES = json.loads((ROOT / "scripts/demo_narration.json").read_text())


def test_demo_figures_and_rows() -> None:
    report = analyse(SAMPLE.read_bytes(), Chart())
    assert len(report.raw) == 25
    assert len(report.validation) == 21 and report.validation["Status"].eq("Pass").all()
    match = report.mapping.iloc[11]
    assert match["Original label"] == "Trade and other receivables"
    assert match["Mapped item"] == "Receivables" and match["Confidence (%)"] == 100
    check = report.validation.iloc[11]
    assert check["Check"] == "Balance sheet balances" and check["Actual"] == 1_000_000
    revenue = report.statements["Income statement"].loc["Revenue"]
    cash = report.statements["Cash flow"].loc["Operating cash flow"]
    assert (revenue["2024"], revenue["2025"]) == (960_000, 1_200_000)
    assert (cash["2024"], cash["2025"]) == (160_000, 200_000)
    captions = {s["id"]: s["caption"] for s in SCENES}
    assert f"{revenue['2025'] / revenue['2024'] - 1:.0%}" in captions["comparison"]
    assert f"A${cash['2024']:,} to A${cash['2025']:,}" in captions["cash"]


@pytest.fixture
def demo(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The browser tools are optional in the extractor's test environment."""
    pytest.importorskip("playwright.sync_api")
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import record_demo

    return record_demo


def test_demo_scenes_and_captions(demo: ModuleType) -> None:
    assert 7 <= len(SCENES) <= 10
    assert SCENES[0]["action"] == "title" and SCENES[-1]["action"] == "credits"
    assert len({s["id"] for s in SCENES}) == len(SCENES)
    for scene in SCENES:
        assert callable(getattr(demo.Walkthrough, scene["action"]))
        assert len(scene["narration"].splitlines()) == 1
        assert 0 < len(scene["caption"]) <= 65
    assert demo.ass_time(59.999) == "0:01:00.00"
    assert demo.ass_time(63.2) == "0:01:03.20"


def test_workbook_preview(demo: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "sample.xlsx"
    path.write_bytes(workbook({SAMPLE.name: analyse(SAMPLE.read_bytes(), Chart())}))
    card = demo.workbook_card(path)
    assert "A$1,200,000" in card and "(A$500,000)" in card
    assert "D&amp;A" in card and "Validation report" in card


def test_opening_frame(demo: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    pixels = bytes([255, 80, 255, 79, 80, 81, 238])
    monkeypatch.setattr(demo.subprocess, "check_output", lambda args: pixels)
    assert demo.first_title_frame(Path("capture.webm")) == 6
