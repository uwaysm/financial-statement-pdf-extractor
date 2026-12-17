"""Resolve labels using explicit overrides before dictionary matching."""

import csv
import re
from io import StringIO
from pathlib import Path

import yaml
from rapidfuzz import fuzz, process

DEFAULT = Path(__file__).resolve().parents[2] / "mapping" / "standard_chart.yaml"
if not DEFAULT.exists():
    DEFAULT = Path(__file__).parent / "chart" / "standard_chart.yaml"


def normalise(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text.casefold()).strip()


def overrides(name: str, data: bytes) -> dict[str, str]:
    text = data.decode("utf-8-sig")
    if name.lower().endswith(".csv"):
        reader = csv.DictReader(StringIO(text))
        if not {"label", "item"} <= set(reader.fieldnames or []):
            raise ValueError("CSV overrides require label,item headings")
        pairs = {r["label"]: r["item"] for r in reader}
    else:
        pairs = yaml.safe_load(text)
    if not isinstance(pairs, dict) or not all(
        isinstance(x, str) and x.strip() for pair in pairs.items() for x in pair
    ):
        raise ValueError("Provide overrides as label to item pairs")
    return pairs


class Chart:
    def __init__(self, path: Path = DEFAULT, changes: dict[str, str] | None = None):
        self.items = yaml.safe_load(path.read_text(encoding="utf8"))
        if not isinstance(self.items, dict) or not self.items:
            raise ValueError("A chart must map item names to lists of synonyms")
        self.lookup = {}
        for item, aliases in self.items.items():
            if (
                not isinstance(item, str)
                or not isinstance(aliases, list)
                or not all(isinstance(a, str) for a in aliases)
            ):
                raise ValueError(f"Invalid chart entry for {item}")
            for name in [item, *aliases]:
                self.lookup[normalise(name)] = item
        self.manual = {}
        for label, target in (changes or {}).items():
            if target not in self.items:
                raise ValueError(f"Unknown chart item: {target}")
            self.manual[normalise(label)] = target

    def match(self, label: str) -> tuple[str | None, str, float]:
        key = normalise(label)
        if key in self.manual:
            return self.manual[key], "Override", 100
        if key in self.lookup:
            item = self.lookup[key]
            return item, "Exact" if normalise(item) == key else "Synonym", 100
        result = process.extractOne(key, list(self.lookup), scorer=fuzz.ratio)
        if result and result[1] >= 88:
            return self.lookup[result[0]], "Fuzzy", round(result[1], 1)
        return None, "Unmapped", 0
