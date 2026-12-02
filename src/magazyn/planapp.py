"""Render the plan as one self-contained HTML file: the app.

The page embeds its data, its typeface and its script, so it opens from disk
with a double click and can be published as a static page. It computes no
results of its own: it adds up the published per-product values and turns
units into money with the margin the user sets.
"""

from __future__ import annotations

import base64
import json
from importlib import resources
from pathlib import Path

from .report import UNICODE_RANGE

FONT_FAMILY = "Instrument Sans"  # SIL Open Font License 1.1, see assets/fonts/OFL-InstrumentSans.txt
FONT_FILE = "instrument-sans-{subset}-wdth-normal.woff2"  # one variable file per subset: weight 400-700, width 75-100%
# names in both languages, the engine, the Excel workbook of the purchase list, the views
SCRIPTS = ("app.i18n.js", "app.core.js", "app.xlsx.js", "app.views.js")


def _fonts_css() -> str:
    fonts = resources.files("magazyn") / "assets" / "fonts"
    rules = []
    for subset, unicode_range in UNICODE_RANGE.items():
        b64 = base64.b64encode((fonts / FONT_FILE.format(subset=subset)).read_bytes()).decode("ascii")
        rules.append(
            f"@font-face{{font-family:'{FONT_FAMILY}';font-style:normal;font-weight:400 700;font-stretch:75% 100%;"
            f"font-display:swap;src:url(data:font/woff2;base64,{b64}) format('woff2');unicode-range:{unicode_range}}}"
        )
    return "\n".join(rules)


def app_script() -> str:
    templates = resources.files("magazyn") / "templates"
    return "\n".join((templates / name).read_text(encoding="utf-8") for name in SCRIPTS)


def render_app(results: dict, out_path: str | Path) -> Path:
    """Write the app for `results` (the content of plan.json) to `out_path`."""
    templates = resources.files("magazyn") / "templates"
    page = (templates / "app.html").read_text(encoding="utf-8")
    payload = json.dumps(results, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")  # keep the JSON inert inside a <script> element
    for marker in ("/*__FONTS__*/", "/*__APP__*/", "__DATA__"):
        if page.count(marker) != 1:
            raise ValueError(f"template marker {marker} must appear exactly once")
    # the data goes in last, so nothing inside it can be mistaken for a marker
    page = page.replace("/*__FONTS__*/", _fonts_css()).replace("/*__APP__*/", app_script()).replace("__DATA__", payload)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    return out_path


def render_app_file(plan_json: str | Path, out_path: str | Path) -> Path:
    return render_app(json.loads(Path(plan_json).read_text(encoding="utf-8")), out_path)
