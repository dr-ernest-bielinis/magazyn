"""The measured approaches as Markdown tables, written from the stamped records.

    python checks/approaches.py <results folder>

Three tables, one per question: the algorithm, the groups of variables, the make-up of the
weekly line. Each holds the calibration in use (bold) and the calibrations that differ from it
in that one choice. The README's tables are this output: no number there is typed by hand.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

LEARNER = {"boosting_poisson": "boosted trees, Poisson loss", "boosting_squared": "boosted trees, squared error",
           "glm_poisson": "Poisson regression, ridge penalty"}
MEMBER = {"model": "model", "copy": "last year", "season": "season line"}
HEAD = ("| {} | R² of the year, tests of the choice | later tests | R² of the weeks, tests of the choice | later tests | R² of the month, all tests | R² of the year, training |\n"
        "|---|---:|---:|---:|---:|---:|---:|")


def main(results: Path) -> str:
    records = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((results / "calibrations").glob("*.json"))]
    selected = json.loads((results / "plan.json").read_text(encoding="utf-8"))["meta"]["calibration"]["id"]
    now = next(r for r in records if r["id"] == selected)
    if any(r["checks"].get("verify_plan", {}).get("differences") != 0 for r in records):
        sys.exit("a record without the stamp of checks/verify_plan.py")
    groups = list(now["model"]["groups_available"])

    def pct(value) -> str:
        return "–" if value is None else f"{value:.1%}".replace("-", "−")

    def row(name: str, r: dict) -> str:
        a, mark = r["accuracy"], "**" if r["id"] == selected else ""
        return (f"| {mark}{name}{mark} | {pct(a['year']['choice']['chosen'])} | {pct(a['year']['choice']['confirmed'])} | {pct(a['week']['choice']['chosen'])} | "
                f"{pct(a['week']['choice']['confirmed'])} | {pct(a['month']['test_r2'])} | {pct(a['year']['train_r2'])} |")

    def variables(r: dict) -> str:
        out = [g for g in groups if g not in r["groups"]]
        return f"{'all ' + str(len(groups)) + ' groups' if not out else 'without ' + ' and '.join(out)}: {r['model']['features']} variables"

    by_year = lambda r: (-r["accuracy"]["year"]["choice"]["chosen"], r["id"])  # noqa: E731
    by_week = lambda r: (-r["accuracy"]["week"]["choice"]["chosen"], r["id"])  # noqa: E731
    tables = [
        ("Algorithm (all variables, line of three)", by_year, lambda r: r["groups"] == now["groups"] and r["line"] == now["line"], lambda r: LEARNER[r["learner"]]),
        (f"Variables ({LEARNER[now['learner']]}; line of three)", by_year, lambda r: r["learner"] == now["learner"] and r["line"] == now["line"], variables),
        ("Weekly line (the model in use)", by_week, lambda r: r["learner"] == now["learner"] and r["groups"] == now["groups"], lambda r: " + ".join(MEMBER[m] for m in r["line"])),
    ]
    blocks = []
    for title, order, keep, name in tables:
        blocks.append("\n".join([HEAD.format(title)] + [row(name(r), r) for r in sorted(filter(keep, records), key=order)]))
    return "\n\n".join(blocks) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(main(Path(sys.argv[1])), end="")
