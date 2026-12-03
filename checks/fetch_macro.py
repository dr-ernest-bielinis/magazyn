"""The macro-economic series of the package against FRED, or read from FRED again.

    python checks/fetch_macro.py --check                      # are the files of the package what FRED serves today?
    python checks/fetch_macro.py --write [--until YYYY-MM-DD] # read the series again and rewrite the files and sources.json

The three files in src/magazyn/assets/macro are the bytes FRED (Federal Reserve Bank of St. Louis) served on the
day named in sources.json, each with its SHA-256. `--check` downloads the same series for the same months and
compares: identical bytes, or the list of months whose value has changed since (a revision by the agency). It
ends with MACRO FILES MATCH FRED (exit 0), with the differences (exit 1), or says that FRED could not be reached
(exit 2), which is no statement about the files.

`--write` is the step of a recalibration on newer sales: it reads the series up to `--until` (today by default)
and rewrites the files and their record. Every calibration that reads the series then gets a new name, because
the checksums of the files are part of it.

Uses the standard library only, no function of the `magazyn` package.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "src" / "magazyn" / "assets" / "macro"
ADDRESS = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={id}&cosd={first}&coed={last}"


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "magazyn (checks/fetch_macro.py)"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def rows(data: bytes) -> dict[str, str]:
    """{month: value as written} of one file; the first line is its header."""
    return dict(line.split(",") for line in data.decode("utf-8").strip().splitlines()[1:])


def check() -> int:
    manifest = json.loads((FOLDER / "sources.json").read_text(encoding="utf-8"))
    print(f"Files read from FRED on {manifest['retrieved']}; compared with FRED on {dt.date.today()}")
    different = 0
    for entry in manifest["series"]:
        mine = (FOLDER / f"{entry['id']}.csv").read_bytes()
        if hashlib.sha256(mine).hexdigest() != entry["sha256"]:
            print(f"  DIFF {entry['id']}: the file of the package is not the one recorded in sources.json")
            different += 1
            continue
        try:
            theirs = download(entry["file"])
        except (urllib.error.URLError, TimeoutError, OSError) as problem:
            print(f"FRED could not be reached ({entry['file']}): {problem}")
            return 2
        if not theirs.startswith(b"observation_date,"):
            print(f"FRED did not answer with a series for {entry['id']} (first bytes: {theirs[:60]!r})")
            return 2
        if theirs == mine:
            print(f"  ok   {entry['id']}: {entry['rows']} months, {entry['bytes']} bytes, SHA-256 {entry['sha256']}")
            continue
        different += 1
        a, b = rows(mine), rows(theirs)
        changed = [f"{month[:7]}: {a.get(month, 'absent')} -> {b.get(month, 'absent')}" for month in sorted(set(a) | set(b)) if a.get(month) != b.get(month)]
        print(f"  DIFF {entry['id']}: {len(changed)} months differ from what FRED serves today" + ("" if changed else " (the same values, written differently)"))
        for line in changed[:24]:
            print(f"         {line}")
    if different:
        print(f"\n{different} of {len(manifest['series'])} series differ")
        return 1
    print("MACRO FILES MATCH FRED")
    return 0


def write(until: dt.date) -> int:
    manifest = json.loads((FOLDER / "sources.json").read_text(encoding="utf-8"))
    for entry in manifest["series"]:
        url = ADDRESS.format(id=entry["id"], first=entry["first"], last=until.isoformat())
        data = download(url)
        months = sorted(rows(data))
        if not data.startswith(f"observation_date,{entry['id']}\n".encode()) or not months:
            sys.exit(f"FRED did not answer with the series {entry['id']}")
        (FOLDER / f"{entry['id']}.csv").write_bytes(data)
        entry.update(file=url, first=months[0], last=months[-1], rows=len(months), bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        print(f"  {entry['id']}: {months[0]} to {months[-1]}, {len(months)} months, SHA-256 {entry['sha256']}")
    manifest["retrieved"] = dt.date.today().isoformat()
    (FOLDER / "sources.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(f"Written to {FOLDER}; run the tests and recalibrate every approach that reads the series")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--check"]:
        sys.exit(check())
    if args[:1] == ["--write"] and len(args) in (1, 3) and (len(args) == 1 or args[1] == "--until"):
        sys.exit(write(dt.date.fromisoformat(args[2]) if len(args) == 3 else dt.date.today()))
    sys.exit(__doc__)
