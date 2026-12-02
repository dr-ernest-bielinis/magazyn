"""Render the dashboard: one self-contained HTML file built from results.json.

The page embeds its data, its typeface and its scripts, so it opens from disk
with a double click and can be published as a static page. It never computes
results; it only formats what the pipeline wrote.
"""

from __future__ import annotations

import base64
import json
from importlib import resources
from pathlib import Path

FONT_FACES = [
    ("Barlow", 400, "barlow-{subset}-400-normal.woff2"),
    ("Barlow", 500, "barlow-{subset}-500-normal.woff2"),
    ("Barlow", 600, "barlow-{subset}-600-normal.woff2"),
    ("Barlow Semi Condensed", 500, "barlow-semi-condensed-{subset}-500-normal.woff2"),
    ("Barlow Semi Condensed", 600, "barlow-semi-condensed-{subset}-600-normal.woff2"),
]
UNICODE_RANGE = {
    "latin-ext": (
        "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,"
        "U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF"
    ),
    "latin": (
        "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,"
        "U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"
    ),
}


def _fonts_css() -> str:
    fonts = resources.files("magazyn") / "assets" / "fonts"
    rules = []
    for family, weight, pattern in FONT_FACES:
        for subset, unicode_range in UNICODE_RANGE.items():
            data = (fonts / pattern.format(subset=subset)).read_bytes()
            b64 = base64.b64encode(data).decode("ascii")
            rules.append(
                f"@font-face{{font-family:'{family}';font-style:normal;font-weight:{weight};font-display:swap;"
                f"src:url(data:font/woff2;base64,{b64}) format('woff2');unicode-range:{unicode_range}}}"
            )
    return "\n".join(rules)


def render(results: dict, out_path: str | Path, notice: str | None = None) -> Path:
    """Write the dashboard for `results` to `out_path`.

    `notice` puts a banner across the top of the page that stays visible while
    scrolling. It marks a page that must not be read as a result, for example
    a layout preview built from the synthetic test data.
    """
    template = (resources.files("magazyn") / "templates" / "dashboard.html").read_text(encoding="utf-8")
    if notice:
        results = {**results, "meta": {**results["meta"], "notice": notice}}
    payload = json.dumps(results, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")  # keep the JSON inert inside a <script> element
    html = template.replace("/*__FONTS__*/", _fonts_css()).replace("__DATA__", payload)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    return out_path


EXTRA_RESULTS = {"retraining": "retraining.json", "stockouts": "stockouts.json"}  # key in the page data -> file next to results.json


def load_results(results_json: str | Path) -> dict:
    """results.json plus the optional studies that live next to it (each adds one section to the page)."""
    results_json = Path(results_json)
    results = json.loads(results_json.read_text(encoding="utf-8"))
    for key, name in EXTRA_RESULTS.items():
        extra = results_json.with_name(name)
        if extra.is_file():
            results[key] = json.loads(extra.read_text(encoding="utf-8"))
    return results


def render_file(results_json: str | Path, out_path: str | Path, notice: str | None = None) -> Path:
    return render(load_results(results_json), out_path, notice)
