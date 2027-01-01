"""python -m feasibility report.json [--out report.html] [--data output/rmi_raw.json]

Builds the numbers, checks the report, and writes the HTML. Exits 1 when the check finds errors,
so a report that falls short cannot slip through a pipeline as a recommendation.
"""

import argparse
import json
import sys
from pathlib import Path

from . import report, rmi
from .render import render


def main() -> int:
    ap = argparse.ArgumentParser(prog="feasibility")
    ap.add_argument("report")
    ap.add_argument("--out")
    ap.add_argument("--data", default=str(rmi.DEFAULT_PATH))
    args = ap.parse_args()

    r = json.loads(Path(args.report).read_text(encoding="utf-8"))
    data = rmi.load(args.data) if Path(args.data).exists() else None
    report.build(r, data)
    errors = report.check(r)
    out = Path(args.out or Path(args.report).with_suffix(".html"))
    out.write_text(render(r), encoding="utf-8")
    report.save(r, Path(args.report).with_name(Path(args.report).stem + ".built.json"))
    for err in errors:
        print("✗", err, file=sys.stderr)
    print(f"{'✓ passed' if not errors else f'✗ {len(errors)} errors'} · {out}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
