"""Tests de humo de la app didáctica (Streamlit 1.65 + SDV 2.x)."""
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
APP = RAIZ / "app.py"


def test_tema_tiene_modo_claro_y_oscuro():
    cfg = tomllib.loads((RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["theme"]["light"]["primaryColor"] == "#4f46e5"
    assert cfg["theme"]["dark"]["primaryColor"] == "#a5b4fc"
    assert cfg["theme"]["light"]["sidebar"]["backgroundColor"] == "#f5f7ff"
