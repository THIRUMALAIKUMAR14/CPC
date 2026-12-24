import json
from pathlib import Path
from typing import Any

import pytest

from app.rules_loader import load_rules
from app.schemas import ImageQuality, OcrLine

FIXTURES_DIR = Path(__file__).parent / "fixtures"
ROW_PITCH = 40
DEFAULT_HEIGHT = 26
CHAR_WIDTH = 14


def lines_from_spec(spec: list[Any]) -> list[OcrLine]:
    """Fixture lines are strings or {text, confidence?, h?}; each line sits on its own row."""
    out = []
    y = 10.0
    for i, item in enumerate(spec):
        d = {"text": item} if isinstance(item, str) else dict(item)
        h = float(d.get("h", DEFAULT_HEIGHT))
        text = d["text"]
        out.append(OcrLine(index=i, text=text, confidence=float(d.get("confidence", 0.97)),
                           bbox=[10.0, y, 10.0 + CHAR_WIDTH * len(text), y + h]))
        y += max(ROW_PITCH, h + 14)
    return out


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def fixture_names() -> list[str]:
    """Synthetic label fixtures ("lines"); real-OCR regression packets ("ocr_lines") have their own tests."""
    return sorted(p.stem for p in FIXTURES_DIR.glob("*.json") if '"lines"' in p.read_text(encoding="utf-8")[:4000])


def quality_from(d: dict[str, Any] | None) -> ImageQuality:
    base = {"width": 1000, "height": 800, "blur_score": 300.0, "brightness": 150.0, "contrast": 60.0, "quality": "good"}
    base.update(d or {})
    return ImageQuality(**base)


@pytest.fixture(autouse=True)
def _no_live_llm(monkeypatch):
    """Tests never call Gemini, whatever backend/.env says."""
    from app.config import get_settings

    monkeypatch.setenv("ENABLE_LLM", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def ruleset():
    return load_rules()
